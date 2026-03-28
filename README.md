# 🛡️ Crisis Command

*Know it. Feel it. Fix it.*

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/PyQt6-Desktop-41CD52?style=flat&logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![Groq API](https://img.shields.io/badge/Groq%20API-LLM-F55036?style=flat)](https://console.groq.com/)
[![NewsAPI](https://img.shields.io/badge/NewsAPI-Headlines-142061?style=flat)](https://newsapi.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-0078D6?style=flat&logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![Made with love by TechyTea](https://img.shields.io/badge/Made%20with%20%E2%9D%A4%EF%B8%8F%20by-TechyTea-ff69b4?style=flat)](https://github.com/harshitaaw)
[![GitHub Repo](https://img.shields.io/badge/GitHub-crisis--command-181717?style=flat&logo=github)](https://github.com/harshitaaw/crisis-command)

**Repository:** [github.com/harshitaaw/crisis-command](https://github.com/harshitaaw/crisis-command)

Built for hackathon — **AI + Gaming** track

---

## 📸 Demo / Screenshots

> 📸 **Screenshots coming soon**

Add your screenshots here:

| Main Menu | World Map | State Dashboard |
| :---: | :---: | :---: |
| `![Main menu](docs/screenshots/main-menu.png)` | `![World map](docs/screenshots/world-map.png)` | `![Dashboard](docs/screenshots/dashboard.png)` |
| *Replace paths after you add images* | | |

---

## 🎯 What Is Crisis Command?

Millions of Indians face crime, harassment, or crisis without knowing **which law applies**, **which helpline to call**, or **which NGO can help tonight**. Statutes like the IPC and the Bharatiya Nyaya Sanhita (BNS) exist on paper, but they are not accessible when fear and confusion peak. The gap between **rights on paper** and **action in real life** is where harm compounds.

**Crisis Command** is a civic intelligence **desktop experience** that closes that gap through **exploration and play**. You move from a **3D world view** into **India’s states**, open a **live crisis dashboard** grounded in real crime data and headlines, and work alongside **ARIA** — an AI analyst that speaks, listens, and reasons with **Indian law, helplines, and NGOs** in plain language.

It is built for a hackathon **AI + Gaming** theme: not entertainment for its own sake, but **gameful discovery** that makes legal literacy and crisis response feel **immediate, human, and actionable**.

---

## ✨ Key Features

### 🌍 Exploration

- **3D interactive world globe** (Three.js inside `QWebEngineView`)
- **Drill-down India state map** (Leaflet.js + GeoJSON)
- **Crisis heatmap** with **real NCRB 2022–style** crime distribution per state

### 🤖 ARIA — AI Voice Analyst

- Powered by **Groq API** (`llama3-70b-8192`) for fast, structured responses
- **Real-time voice input** (SpeechRecognition + PyAudio) and **speech output** (pyttsx3)
- Grounded guidance on **IPC sections**, **BNS 2023**, **real helplines**, and **NGO / legal-aid pointers**
- Adapts tone to **help**, **information**, **NGO routing**, or **conversation**
- **Animated face** in the center panel with listening, thinking, and talking states

### 📰 Live Intelligence

- **Live crime and crisis headlines** via **NewsAPI**
- **State-wise** statistics, charts, and KPIs (matplotlib)
- **Threat level** gauge and crisis meter per state

### ⚖️ Legal Intelligence

- **IPC** and **BNS 2023** section references in responses
- **Step-by-step** guidance on reporting and safeguarding
- **NGO and helpline** style information (women / child / cyber / legal aid)
- **District Legal Services Authority**–style civic pointers where applicable

### 💬 Smart Conversation

- **ChatGPT-style** conversation history with persistence
- **Session save / reload** (e.g. `conversations.json`)
- **Advisor panel** for typed questions with structured, color-aware UI

### 📄 Reporting

- **Export PDF** crisis / state analysis reports (**ReportLab**)

---

## 🧱 Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **UI** | Python, **PyQt6**, `QWebEngineView` | Native desktop shell; embedded HTML/JS for globe & maps |
| **3D / Maps** | **Three.js**, **Leaflet.js**, **GeoJSON** | World globe; India state drill-down |
| **AI / LLM** | **Groq API** (`llama3-70b-8192`) | ARIA reasoning, legal/civic answers |
| **Voice input** | **SpeechRecognition**, **PyAudio** | Microphone capture & STT |
| **Voice output** | **pyttsx3** | On-device TTS for ARIA |
| **News data** | **NewsAPI** | Live headlines per topic / region |
| **Crime data** | NCRB-aligned datasets / bundled stats | Charts, threat levels, state context |
| **Charts** | **matplotlib** | Left-panel gauges and distributions |
| **PDF export** | **ReportLab** | Branded crisis reports |
| **Packaging** | `venv`, `requirements.txt` | Reproducible dev & demo setup |

---

## 📁 Project Structure

```text
crisis-command/
├── main.py                      # Application entry point
├── requirements.txt
├── README.md
├── .env.example                 # Template for API keys (copy to .env)
├── conversations.json           # Persisted chat sessions (runtime)
│
├── crisis_command/
│   ├── __init__.py
│   ├── voice_engine.py          # Mic + TTS workers, VoiceManager
│   ├── screens/
│   │   ├── main_menu_screen.py
│   │   ├── worldmap_screen.py   # Three.js globe
│   │   ├── india_map_screen.py  # Leaflet + GeoJSON
│   │   ├── dashboard_screen.py  # ARIA center + advisor + intel
│   │   ├── left_panel_widget.py # Stats / charts
│   │   └── avatar_center_widget.py
│   ├── services/
│   │   ├── groq_service.py      # Groq / ARIA prompts
│   │   ├── newsapi_service.py
│   │   ├── rss_news_service.py
│   │   └── export_report.py     # ReportLab PDFs
│   ├── assets/
│   │   └── geo/
│   │       ├── world.geojson
│   │       └── india_states.geojson
│   ├── data/                    # Crime / news caches (optional)
│   ├── ui/
│   ├── models/
│   ├── controllers/
│   └── utils/
│
└── docs/
    └── screenshots/             # Add demo images here (see table above)
```

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.11+**
- **Windows 10 / 11** (tested)
- **Microphone** (for voice features)
- **Internet connection** (Groq, NewsAPI, cloud STT as configured)

### Installation

**Step 1 — Clone**

```bash
git clone https://github.com/harshitaaw/crisis-command.git
cd crisis-command
```

**Step 2 — Virtual environment**

```bash
python -m venv venv
venv\Scripts\activate
```

**Step 3 — Dependencies**

```bash
pip install -r requirements.txt
```

**Step 4 — Environment variables**

Copy `.env.example` to `.env` and fill in:

```env
GROQ_API_KEY=your_groq_api_key_here
NEWSAPI_KEY=your_newsapi_key_here
```

**Step 5 — Run**

```bash
python main.py
```

### API keys (free tiers)

| Service | Where to get it | Cost |
| :--- | :--- | :--- |
| **Groq** | [console.groq.com](https://console.groq.com) | **Free** tier available |
| **NewsAPI** | [newsapi.org](https://newsapi.org) | **Free** developer tier |

> **Both Groq and NewsAPI offer free access suitable for demos and hackathons.** Keep keys in `.env` and never commit them.

**Security:** `.env`, `conversations.json`, and virtualenv folders are listed in [`.gitignore`](.gitignore). Do not paste API keys into issues or pull requests.

---

## 🎮 How to Use

1. 🧑‍✈️ **Enter your name** on the main menu → **START MISSION**
2. 🌍 **Explore the 3D world globe** → select **India**
3. 🗺️ **Click a state** on the India map to open its **crisis dashboard**
4. 🎙️ **Talk to ARIA** — click the **mic** or press **SPACE** (when focused)
5. ⌨️ **Type** in the **AI Advisor** panel for deeper legal and civic guidance

---

## 💬 ARIA Capabilities — Example Conversations

> **👤 You:** “My sister was harassed at workplace. What should we do?”  
> **🤖 ARIA:** “**SITUATION:** Workplace sexual harassment…  
> **LAW:** POSH Act 2013, IPC Section 354A…  
> **ACTION:** 1. File complaint with ICC…”

> **👤 You:** “Which NGOs help with domestic violence in Delhi?”  
> **🤖 ARIA:** “Dilaasa — 022-24107000, iCall — 9152987821…”

> **👤 You:** “What is IPC 420?”  
> **🤖 ARIA:** “IPC 420 covers cheating and dishonestly inducing delivery of property…”

*Responses are model-generated and for civic awareness only — not a substitute for qualified legal counsel.*

---

## 📚 Real Data & Knowledge Sources

- **NCRB Crime Statistics** (2022 baseline for distributions / narratives)
- **NewsAPI** — live headlines
- **Indian Penal Code (IPC)** — section references
- **Bharatiya Nyaya Sanhita (BNS) 2023** — modern code alignment
- **National / state helpline** and **NGO** databases (embedded in prompts and UI copy)

---

## 🏆 Hackathon Context

Built for **[Hackathon Name]** — **AI + Gaming** track, by **Team TechyTea**, in **~48 hours**.

**Core innovation:** a **civic intelligence game** where an **AI analyst knows Indian law and institutions** and can **talk and listen in real time**, turning abstract rights into **guided, state-aware action** on the desktop.

---

## 🗺️ Future Roadmap

- [x] 3D world globe exploration  
- [x] India state drill-down map  
- [x] ARIA voice AI analyst  
- [x] Real crime data + live news  
- [x] IPC / BNS legal reference  
- [ ] All countries data (not just India)  
- [ ] Mobile app version  
- [ ] Real-time crime API integration  
- [ ] Multi-language support (Hindi, regional)  
- [ ] Community reporting feature  
- [ ] Integration with police complaint portals  

---

## 🤝 Contributing

Contributions are welcome. Please open an **issue** first for larger changes, then submit a **pull request** with a clear description and screenshots where UI is affected. Follow existing code style and keep secrets out of the repo.

---

## 📜 License

**MIT License** — **TechyTea** © 2026

See [LICENSE](LICENSE) for full text.

---

## 💜 Made By

**Team TechyTea**  
*Built with passion for civic tech and AI.*

- **GitHub:** [@harshitaaw](https://github.com/harshitaaw)

---

If this project helped you or you find it interesting, please ⭐ **star the repository**!
