import json
import os
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from kerykeion import AstrologicalSubjectFactory
from pydantic import BaseModel, Field

# Load GEMINI_API_KEY from the .env file
load_dotenv()

SIGN_NAMES = {
    0: "Aries",
    1: "Taurus",
    2: "Gemini",
    3: "Cancer",
    4: "Leo",
    5: "Virgo",
    6: "Libra",
    7: "Scorpio",
    8: "Sagittarius",
    9: "Capricorn",
    10: "Aquarius",
    11: "Pisces",
}

PLANET_ATTRS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn")

# Fast, lightweight models tried silently in order (never shown to users)
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-3.5-flash",
]

PER_MODEL_TIMEOUT_SECONDS = 15
CACHE_VERSION = "v3"
CACHE_FILE = Path(__file__).with_name("horoscope_cache.json")


# 1. Define a fuller, more grounded structured output schema
class DailyHoroscope(BaseModel):
    sky_highlight: str = Field(
        description=(
            "2-3 plain-English sentences connecting 2-3 real planetary positions, any retrograde "
            "planet, or the Moon phase from today's data to why the day feels the way it does for "
            "this sign. Do not invent aspect degrees or transits not listed."
        )
    )
    overall_vibe: str = Field(
        description=(
            "4-5 grounded sentences describing the overall mood, mental pace, and emotional tone "
            "of the day using relatable everyday feelings rather than mystical clichés."
        )
    )
    morning: str = Field(
        description=(
            "2-3 sentences on how the morning starts—initial mindset, focus level, and the smartest "
            "way to open the day."
        )
    )
    afternoon: str = Field(
        description=(
            "2-3 sentences on midday energy, conversations, decision-making, or any subtle dip or "
            "friction to navigate."
        )
    )
    evening: str = Field(
        description=(
            "2-3 sentences on how the evening winds down—energy shift, social tone, or what brings "
            "quiet clarity before sleep."
        )
    )
    career: str = Field(
        description=(
            "3-4 specific, practical sentences for work, studies, personal projects, deadlines, or "
            "money choices today. Phrase situations broadly enough to fit a student, freelancer, "
            "or employee."
        )
    )
    relationships: str = Field(
        description=(
            "3-4 realistic sentences covering partner, family, or friendships—tone of conversations, "
            "unspoken expectations, and how to keep things steady."
        )
    )
    mind_and_energy: str = Field(
        description=(
            "2-3 sentences on mental bandwidth, pacing, stress triggers, rest, or physical energy "
            "throughout the day."
        )
    )
    watch_out_for: str = Field(
        description=(
            "Exactly 2 candid sentences: first naming one realistic blind spot, impatience trigger, "
            "or habit to watch today, and second explaining a simple way to catch yourself early."
        )
    )
    advice: str = Field(
        description="2 clear, grounded sentences giving one practical takeaway for the day."
    )
    best_window: str = Field(
        description="Short best time window of day, e.g., 'Late afternoon (4:00–6:00 PM)'."
    )
    lucky_color: str = Field(description="A single lucky color for today.")


# 2. Local greeting so cached sign readings still feel personal
def build_greeting(name: str, sign: str) -> str:
    hour = datetime.now().hour
    if hour < 12:
        salutation = "Good morning"
    elif hour < 17:
        salutation = "Good afternoon"
    else:
        salutation = "Good evening"
    return f"{salutation}, {name}! Here is your daily {sign} reading."


# 3. Daily cache helpers (v3 key ignores older cached versions automatically)
def load_cache() -> dict:
    if not CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_cache(cache: dict) -> None:
    today_prefix = f"{CACHE_VERSION}:{date.today().isoformat()}:"
    todays_only = {k: v for k, v in cache.items() if k.startswith(today_prefix)}
    try:
        CACHE_FILE.write_text(json.dumps(todays_only, indent=2), encoding="utf-8")
    except OSError:
        pass


# 4. Convert kerykeion's sign number/code (e.g., 8 / 'Sag') to a full sign name
def get_full_sign_name(point) -> str:
    sign_num = getattr(point, "sign_num", None)
    if isinstance(sign_num, int) and sign_num in SIGN_NAMES:
        return SIGN_NAMES[sign_num]
    return str(getattr(point, "sign", "Unknown"))


# 5. Read dates in common formats (like 24/02/2007 or 2007-02-24)
def parse_dob(dob_input: str) -> date:
    cleaned = dob_input.strip()
    accepted_formats = [
        "%d/%m/%Y",   # e.g., 24/02/2007
        "%d-%m-%Y",   # e.g., 24-02-2007
        "%Y-%m-%d",   # e.g., 2007-02-24
        "%Y/%m/%d",   # e.g., 2007/02/24
        "%d %b %Y",   # e.g., 24 Feb 2007
        "%d %B %Y",   # e.g., 24 February 2007
    ]
    for fmt in accepted_formats:
        try:
            dob = datetime.strptime(cleaned, fmt).date()
            if dob > date.today():
                raise ValueError("Date of birth cannot be in the future.")
            return dob
        except ValueError as exc:
            if "future" in str(exc):
                raise
            continue

    raise ValueError(
        "Could not read that date. Try something like 24/02/2007, 24-02-2007, or 24 Feb 2007."
    )


# 6. Calculate the user's Sun sign from real ephemeris data (noon UTC fallback)
def get_birth_sun_info(name: str, dob: date) -> dict:
    chart = AstrologicalSubjectFactory.from_birth_data(
        name=name,
        year=dob.year,
        month=dob.month,
        day=dob.day,
        hour=12,
        minute=0,
        lng=0.0,
        lat=0.0,
        tz_str="UTC",
        online=False,
        suppress_geonames_warning=True,
    )
    sun = chart.sun
    if sun is None:
        raise RuntimeError("Could not calculate birth Sun position.")

    degree = float(sun.position)
    return {
        "sign": get_full_sign_name(sun),
        "degree": degree,
        "element": sun.element,
        "quality": sun.quality,
        "is_cusp": degree < 1.0 or degree > 29.0,
    }


# 7. Calculate today's real planetary transits and Moon phase
def get_today_sky_data() -> dict:
    now_utc = datetime.now(timezone.utc)
    chart = AstrologicalSubjectFactory.from_birth_data(
        name="Today",
        year=now_utc.year,
        month=now_utc.month,
        day=now_utc.day,
        hour=now_utc.hour,
        minute=now_utc.minute,
        lng=0.0,
        lat=0.0,
        tz_str="UTC",
        online=False,
        suppress_geonames_warning=True,
    )

    lines = []
    retrograde_planets = []

    for attr in PLANET_ATTRS:
        point = getattr(chart, attr, None)
        if point is None:
            continue
        sign_name = get_full_sign_name(point)
        is_retro = bool(getattr(point, "retrograde", False))
        status = " (Retrograde)" if is_retro else ""
        lines.append(f"- {point.name}: {point.position:.1f}° {sign_name}{status}")
        if is_retro:
            retrograde_planets.append(point.name)

    lunar = getattr(chart, "lunar_phase", None)
    if lunar is not None:
        moon_phase_text = f"{lunar.moon_phase_name} ({lunar.stage})"
    else:
        moon_phase_text = "Unavailable"

    return {
        "timestamp_utc": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "planets_text": "\n".join(lines),
        "retrograde_text": ", ".join(retrograde_planets) if retrograde_planets else "None",
        "moon_phase": moon_phase_text,
    }


# 8. Detect API key errors so they fail fast with a clear message
def is_auth_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 401:
        return True
    message = str(exc).lower()
    return any(
        hint in message
        for hint in ("api_key_invalid", "invalid api key", "unauthorized", "error code: 401")
    )


def _call_single_model(model_name: str, prompt: str) -> DailyHoroscope:
    client = genai.Client()
    interaction = client.interactions.create(
        model=model_name,
        system_instruction=(
            "You are a thoughtful, observant Western astrologer writing realistic daily horoscopes "
            "that help a person genuinely recognize and navigate their day. "
            "Write directly to the reader using 'you' and 'your' in warm, calm, believable language. "
            "Ground every point in universal everyday moments—unfinished tasks, shifting plans, "
            "pending messages, conversations, pacing, rest, and clear boundaries—so the reading "
            "feels natural whether the reader is a student, freelancer, employee, or at home. "
            "Avoid narrow lifestyle assumptions such as corporate office meetings, colleagues' emails, "
            "tending household plants, pets, or commuting unless phrased generally. "
            "Balance positives with realistic trade-offs or friction rather than non-stop optimism. "
            "Avoid clichés such as 'the universe is guiding you', 'big changes await', or 'embrace the journey'. "
            "Use ONLY the exact planetary positions, retrograde states, and Moon phase supplied—never invent "
            "extra transits or aspect degrees."
        ),
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": DailyHoroscope.model_json_schema(),
        },
    )
    return DailyHoroscope.model_validate_json(interaction.output_text)


# Daemon thread cutoff ensures stalled requests do not keep Python hanging
def call_with_timeout(model_name: str, prompt: str, timeout_seconds: float) -> DailyHoroscope:
    result_box: dict = {}
    done = threading.Event()

    def worker() -> None:
        try:
            result_box["reading"] = _call_single_model(model_name, prompt)
        except Exception as exc:
            result_box["error"] = exc
        finally:
            done.set()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    if not done.wait(timeout=timeout_seconds):
        raise TimeoutError("Request timed out.")
    if "error" in result_box:
        raise result_box["error"]
    return result_box["reading"]


# 9. Silently fetch today's reading (cache first, then fast AI calls)
def get_daily_reading(sun_info: dict, sky_data: dict) -> DailyHoroscope:
    sign = sun_info["sign"]
    cache_key = f"{CACHE_VERSION}:{date.today().isoformat()}:{sign}"
    cache = load_cache()

    if cache_key in cache:
        try:
            return DailyHoroscope.model_validate(cache[cache_key])
        except Exception:
            pass

    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("Missing GEMINI_API_KEY in your .env file.")

    today_str = date.today().strftime("%A, %B %d, %Y")
    retro_instruction = (
        f"Make sure to briefly weave in today's retrograde planet(s) ({sky_data['retrograde_text']}) "
        "rather than leaving them out."
        if sky_data["retrograde_text"] != "None"
        else "No listed planets are retrograde today; do not claim any are retrograde."
    )

    prompt = (
        f"Date: {today_str}\n"
        f"Zodiac Sign: {sign} ({sun_info['element']} element / {sun_info['quality']} modality)\n\n"
        f"Today's Real Sky ({sky_data['timestamp_utc']}):\n"
        f"{sky_data['planets_text']}\n"
        f"- Moon Phase: {sky_data['moon_phase']}\n"
        f"- Retrograde: {sky_data['retrograde_text']}\n\n"
        f"{retro_instruction}\n"
        f"Write a thorough, realistic, easy-to-believe daily horoscope (~450-550 words across all fields) "
        f"strictly grounded in the sky data above. Make every section feel specific to {sign}'s typical "
        f"temperament interacting with today's planetary positions and Moon phase, including natural highs, "
        f"mild tensions, and practical actions."
    )

    for model_name in MODEL_CANDIDATES:
        try:
            reading = call_with_timeout(model_name, prompt, PER_MODEL_TIMEOUT_SECONDS)
            cache[cache_key] = reading.model_dump()
            save_cache(cache)
            return reading
        except Exception as exc:
            if is_auth_error(exc):
                raise RuntimeError("API key error. Check GEMINI_API_KEY in your .env file.")
            continue

    raise RuntimeError("The reading service is busy right now. Please try again in a moment.")


# 10. Run the CLI app
def main():
    print("--- Daily Horoscope Generator ---")

    while True:
        name = input("Enter your name: ").strip()
        if name:
            break
        print("Please enter a name so I can personalize your reading.")

    while True:
        dob_input = input("Enter your Date of Birth (e.g., 24/02/2007): ").strip()
        try:
            dob = parse_dob(dob_input)
            break
        except ValueError as err:
            print(f"{err}\n")

    try:
        sun_info = get_birth_sun_info(name, dob)
        sky_data = get_today_sky_data()
    except Exception as exc:
        print(f"Could not calculate planetary data: {exc}")
        return

    print(
        f"\nBirth Sun Sign: {sun_info['sign']} "
        f"({sun_info['degree']:.1f}°, {sun_info['element']} / {sun_info['quality']})"
    )
    if sun_info["is_cusp"]:
        print("Note: Your birthday falls right near a sign boundary (cusp), so birth time can matter.")

    print(f"\n--- Today's Real Sky ({sky_data['timestamp_utc']}) ---")
    print(sky_data["planets_text"])
    print(f"- Moon Phase: {sky_data['moon_phase']}")
    print(f"- Retrograde: {sky_data['retrograde_text']}")

    print(f"\nFetching today's reading for {name} ({sun_info['sign']})...\n")

    try:
        reading = get_daily_reading(sun_info, sky_data)
    except Exception as exc:
        print(exc)
        return

    print(f"{build_greeting(name, sun_info['sign'])}\n")
    print(f"Sky Highlight:\n{reading.sky_highlight}\n")
    print(f"Overall Vibe:\n{reading.overall_vibe}\n")
    print(f"Morning:\n{reading.morning}\n")
    print(f"Afternoon:\n{reading.afternoon}\n")
    print(f"Evening:\n{reading.evening}\n")
    print(f"Career & Studies:\n{reading.career}\n")
    print(f"Relationships:\n{reading.relationships}\n")
    print(f"Energy & Focus:\n{reading.mind_and_energy}\n")
    print(f"Watch Out For:\n{reading.watch_out_for}\n")
    print(f"Daily Advice:\n{reading.advice}\n")
    print(f"Best Window: {reading.best_window}")
    print(f"Lucky Color: {reading.lucky_color}")


if __name__ == "__main__":
    main()