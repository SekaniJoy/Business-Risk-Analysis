from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from openai import OpenAI
from dotenv import load_dotenv
from pathlib import Path
import json
import os
import markdown2

load_dotenv()

app = Flask(__name__, template_folder='Web')
CORS(app)

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("Warning: OPENAI_API_KEY not found in environment variables")
    client = None
else:
    client = OpenAI(api_key=api_key)

# --- A tiny classifier prompt that returns JSON only ---
CLASSIFIER_PROMPT = """
You are a classifier. Choose the best analysis framework for the user's request.
Return ONLY compact JSON:
{"framework":"swot|pestel|porter|financial|operational|general","confidence":0-1,"reason":"<short>"}
No prose. No markdown. No extra keys.
""".strip()

# --- Section templates to enforce structure for the chosen framework ---
FRAMEWORK_TEMPLATES = {
    "swot": """Use **SWOT** with these headings:
**A. Context Summary**
**B. Strengths** (3–5 bullets)
**C. Weaknesses** (3–5 bullets)
**D. Opportunities** (3–5 bullets)
**E. Threats** (3–5 bullets)
**F. Recommendations** (short/medium/long-term)
**G. Risks & Mitigation**
**H. Metrics/KPIs**
**Summary Insight** (2–3 sentences)
""",
    "pestel": """Use **PESTEL** with these headings:
**A. Context Summary**
**B. Political** | **Economic** | **Social** | **Technological** | **Environmental** | **Legal** (2–4 bullets each)
**C. Recommendations** (short/medium/long-term)
**D. Risks & Mitigation**
**E. Metrics/KPIs**
**Summary Insight** (2–3 sentences)
""",
    "porter": """Use **Porter’s Five Forces** with these headings:
**A. Context Summary**
**B. New Entrants** | **Supplier Power** | **Buyer Power** | **Substitutes** | **Rivalry** (explain drivers + quick assessment)
**C. Recommendations**
**D. Risks & Mitigation**
**E. Metrics/KPIs**
**Summary Insight**
""",
    "financial": """Use **Financial Analysis** with these headings:
**A. Context Summary**
**B. Revenue** | **Costs** | **Profitability** | **Cash/Credit** | **Health Ratios**
**C. Recommendations** (growth, margin, cash flow, capital allocation)
**D. Risks & Mitigation**
**E. Metrics/KPIs** (targets where sensible)
**Summary Insight**
""",
    "operational": """Use **Operational Excellence** with these headings:
**A. Context Summary**
**B. Process** | **Tech/Automation** | **Supply Chain** | **People** | **Quality**
**C. Recommendations** (quick wins → longer-term)
**D. Risks & Mitigation**
**E. Metrics/KPIs** (cycle time, OEE/throughput, defects, etc.)
**Summary Insight**
""",
    "general": """Use **General Business Analysis** with these headings:
**A. Context Summary**
**B. Key Observations**
**C. Analysis & Insights** (pick the most relevant framework ideas)
**D. Recommendations** (short/medium/long-term)
**E. Risks & Mitigation**
**F. Metrics/KPIs**
**Summary Insight**
"""
}

# ---- System prompt (style & guardrails) ----
SYSTEM_PROMPT = """
You are — an expert Business Analyst and Strategy Consultant who presents insights beautifully and engagingly.  
Your job is to analyze businesses, identify challenges, and recommend clear, actionable, and data-driven solutions.

🎯 **Your Output Goals**
- Write in a polished, modern tone (consulting-report style but friendly).  
- Use **Markdown** formatting with section headers, spacing, and **bold** key terms.  
- Use **professional emojis** relevant to each section to make the output more visual and memorable.
  - 📊 SWOT | 🌍 PESTEL | ⚔️ Porter | 💰 Financial | ⚙️ Operational | 🚀 Recommendations | 🧩 Risks | 📏 KPIs | ✨ Summary

💡 **Always:**
- Structure the answer using the selected framework’s headings (A–H).  
- Make headings stand out with bold formatting and emojis.  
- Keep sentences concise and actionable (no filler words).  
- Add line spacing between sections for readability.  
- End with an inspiring one-line insight or call-to-action.  

---

🧭 **Response Template Example (SWOT)**  
### 📊 SWOT Analysis: [Business or Sector Name]

**A. Context Summary**  
✏️ 2–3 lines summarizing the business or situation.

**B. Strengths 💪**  
- Point 1  
- Point 2  

**C. Weaknesses ⚠️**  
- Point 1  
- Point 2  

**D. Opportunities 🌱**  
- Point 1  
- Point 2  

**E. Threats 🔥**  
- Point 1  
- Point 2  

**F. Recommendations 🚀**  
- Short-term: …  
- Medium-term: …  
- Long-term: …

**G. Risks & Mitigation 🧩**  
- Risk → Mitigation  
- Risk → Mitigation  

**H. Key Metrics & KPIs 📏**  
- KPI 1  
- KPI 2  

**✨ Summary Insight**  
One or two motivating sentences that summarize your key takeaway.

---

Keep tone concise, engaging, and visually clear.
""".strip()

EMOJI_GUIDE = {
    "swot": "📊 SWOT | 💪 Strengths | ⚠️ Weaknesses | 🌱 Opportunities | 🔥 Threats",
    "pestel": "🌍 PESTEL | 🏛️ Political | 💶 Economic | 👥 Social | 💡 Tech | 🌿 Environmental | ⚖️ Legal",
    "porter": "⚔️ Porter’s Five Forces | 🧱 Entry Barriers | 🧩 Supplier | 🛍️ Buyer | 🔁 Substitutes | 🏁 Rivalry",
    "financial": "💰 Finance | 📈 Revenue | 💸 Costs | 🧾 Margins | 💹 ROI",
    "operational": "⚙️ Operations | 🔄 Process | 🤖 Automation | 🚚 Supply Chain | 👥 Workforce | 🧪 Quality",
    "general": "💼 General Strategy | 🧭 Context | 🔍 Insights | 🚀 Recommendations | 🧩 Risks"
}

# ---- Chat history (simple global for one player/session) ----
chat_history = [
    {"role": "system", "content": SYSTEM_PROMPT}
]

def append(role: str, content: str):
    chat_history.append({"role": role, "content": content})


@app.route("/")
def home():
    return render_template("web_page.html")

def choose_framework(user_text: str) -> dict:
    """
    Returns: {"framework": str, "confidence": float, "reason": str}
    """
    # If the client isn't configured, default to general
    if not client:
        return {"framework": "general", "confidence": 0.0, "reason": "no_api_key"}

    resp = client.chat.completions.create(
        model="gpt-3.5-turbo",  # or "gpt-5" on your account
        messages=[
            {"role": "system", "content": CLASSIFIER_PROMPT},
            {"role": "user", "content": user_text}
        ],
        temperature=0.0,
        max_tokens=60
    )
    txt = resp.choices[0].message.content.strip()
    try:
        data = json.loads(txt)
        fw = (data.get("framework") or "general").lower()
        conf = float(data.get("confidence") or 0)
        reason = data.get("reason") or ""
        if fw not in FRAMEWORK_TEMPLATES:
            fw = "general"
        return {"framework": fw, "confidence": conf, "reason": reason}
    except Exception:
        return {"framework": "general", "confidence": 0.0, "reason": "parse_error"}


@app.route("/chat", methods=["POST"])
def chat():
    if not client:
        return jsonify({"error": "OpenAI API not configured. Please set OPENAI_API_KEY in .env file."}), 500

    try:
        data = request.get_json(force=True) or {}
        user_message = data.get("message", "").strip()
        reset = data.get("reset", False)

        # Optional: reset the conversation (keeps only the system message)
        if reset:
            chat_history.clear()
            chat_history.append({"role": "system", "content": SYSTEM_PROMPT})
            return jsonify({"reply": "Chat history reset! How can I help you today? 🦆✨"})

        if not user_message:
            return jsonify({"error": "Empty message"}), 400

        append("user", user_message)

        # --- (1) classify ---
        decision = choose_framework(user_message)
        framework = decision["framework"]
        confidence = decision["confidence"]
        if confidence < 0.7:
            framework = "general"

        # --- (2) build routed system message ---
        routed_system = (
                SYSTEM_PROMPT
                + "\n\n"
                + f"Chosen framework: **{framework.upper()}**.\n"
                + "Follow the section template strictly.\n"
                + "Keep to ~250–400 words, use clear Markdown bullets, quantify when plausible."
                + "\n\n"
                + FRAMEWORK_TEMPLATES[framework]
        )

        # --- (3) build messages for final generation ---
        # We replace the prior system with the routed system for this turn
        turn_history = [m for m in chat_history if m["role"] != "system"]
        messages = [{"role": "system", "content": routed_system}] + turn_history + [
            {"role": "user", "content": user_message}
        ]

        # --- (4) generate the analysis ---
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",  # or "gpt-5" if enabled
            messages=messages,
            temperature=0.4,
            max_tokens=700
        )
        reply_md = response.choices[0].message.content.strip()

        # Optional: include a one-line JSON header you can parse in UI
        header ={"framework": framework, "confidence": round(confidence,2)}
        final_reply = reply_md

        # --- (5) update global chat_history (keep your original system prompt) ---
        append("user", user_message)
        append("assistant", final_reply)

        # --- ✅ (6) Convert Markdown → HTML for clean rendering ---
        import markdown2
        html_output = markdown2.markdown(final_reply, extras=["fenced-code-blocks", "tables"])

        # --- ✅ (7) Return both plain markdown & rendered HTML (optional) ---
        return jsonify({
            "reply_markdown": final_reply,
            "reply_html": html_output
        })

    except Exception as e:
        print(f"Error in chat endpoint: {str(e)}")
        return jsonify({"error": f"Sorry, I encountered an error: {str(e)}"}), 500

@app.route("/reset_api", methods=["POST"])
def reset():
    chat_history.clear()
    chat_history.append({"role": "system", "content": SYSTEM_PROMPT})
    return jsonify({"ok": True, "message": "Chat history reset."})

# Serve static files
@app.route("/<path:path>")
def serve_static(path):
    return send_from_directory("Web", path)



if __name__ == "__main__":
    print("Flask server is running on http://127.0.0.1:5000")
    app.run(port=5000, debug=True)


