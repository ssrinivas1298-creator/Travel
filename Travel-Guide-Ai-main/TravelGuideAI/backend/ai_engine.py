import os
from dotenv import load_dotenv

load_dotenv(override=True)

# Use HuggingFace Inference API (no local torch needed)
try:
    from huggingface_hub import InferenceClient
    HF_AVAILABLE = True
except ImportError:
    HF_AVAILABLE = False

MODEL_NAME = "google/flan-t5-base"


def _build_prompt(destination, days, interests, budget):
    interests_text = ", ".join(interests)
    return f"""You are a friendly and professional travel guide.

Create a {days}-day travel itinerary for {destination}.

Traveler preferences:
- Interests: {interests_text}
- Budget: {budget}

For each day include:
- Morning activities
- Afternoon activities
- Evening activities
- Local food recommendations
- Travel tips

Format clearly with headings for each day."""


def _generate_via_api(prompt):
    """Generate using HuggingFace free Inference API."""
    hf_token = os.getenv("HF_TOKEN", None)
    client = InferenceClient(model=MODEL_NAME, token=hf_token)
    result = client.text_generation(prompt, max_new_tokens=600, temperature=0.8)
    return result


def _generate_fallback(destination, days, interests, budget):
    """Fallback template-based itinerary when API is unavailable."""
    interests_text = ", ".join(interests)
    lines = [f"# 🌍 {days}-Day Travel Itinerary for {destination}\n"]
    lines.append(f"**Budget:** {budget} | **Interests:** {interests_text}\n")
    lines.append("---\n")

    for day in range(1, days + 1):
        lines.append(f"## Day {day}\n")
        lines.append(f"### 🌅 Morning")
        lines.append(f"- Explore popular {interests[0] if interests else 'local'} spots in {destination}")
        lines.append(f"- Visit local markets and scenic areas\n")
        lines.append(f"### ☀️ Afternoon")
        lines.append(f"- Enjoy {interests[1] if len(interests) > 1 else 'sightseeing'} activities")
        lines.append(f"- Try local cuisine at nearby restaurants\n")
        lines.append(f"### 🌙 Evening")
        lines.append(f"- Experience the nightlife and cultural events")
        lines.append(f"- Dinner at a {'budget-friendly' if budget == 'Low' else 'recommended'} restaurant\n")
        lines.append(f"### 🍽️ Food Recommendation")
        lines.append(f"- Try the local specialty dishes of {destination}\n")
        lines.append(f"### 💡 Travel Tip")
        lines.append(f"- Keep your belongings safe and stay hydrated\n")
        lines.append("---\n")

    lines.append(f"\n*Enjoy your trip to {destination}! 🎒✈️*")
    return "\n".join(lines)


def generate_itinerary(destination, days, interests, budget):
    prompt = _build_prompt(destination, days, interests, budget)

    # Try HuggingFace Inference API first
    if HF_AVAILABLE:
        try:
            result = _generate_via_api(prompt)
            if result and len(result.strip()) > 50:
                return result
        except Exception as e:
            print(f"HF API error (using fallback): {e}")

    # Fallback to template
    return _generate_fallback(destination, days, interests, budget)


if __name__ == "__main__":
    print("Testing generate_itinerary...")
    result = generate_itinerary("Goa", 3, ["Beaches", "Party"], "Medium")
    print("\nGenerated Itinerary:")
    print(result)
