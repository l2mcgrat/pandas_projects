"""Relational SQLite + JSON workbench backing the four interactive intake tables.

Tables:
  1. study_queue   — "To Study with Data" (research questions, datasets, status, live study & LaTeX links)
  2. wishlist_todos — "To-Do & Website Wishlist" (prioritized site & research tasks)
  3. rap_lyrics    — "Spontaneous Rap Lyric Table" (with a bucket dropdown for the 6 Rap subsubsections)
  4. voice_notes   — "Voice Recording -> Journal / Podcast" (audio metadata, transcript, summary, destination)

Run ``python -B -m site_content.workbench`` to inspect or append entries from the terminal
or from a GitHub Mobile workflow commit. During the site build, ``load_workbench(root)``
validates every row against the site atlas, syncs ``records/workbench/workbench.db`` (SQLite),
and returns JSON/CSV-ready structures for ``Workbench/index.html`` and the Database destinations.
"""

from __future__ import annotations

from contextlib import closing
import argparse
from datetime import date
import json
from pathlib import Path
import sqlite3
from typing import Any
import wave

from .atlas import NODES
from .catalog import RAP_PAGES
from .gemini_log import VALID_INTENTS, load_gemini_log
from .theory_map import entry_atlas_paths, parse_atlas_path_list

WORKBENCH_ROUTE = "Workbench/index.html"
SEED_PATH = "records/workbench/workbench.json"
SQLITE_PATH = "records/workbench/workbench.db"

RAP_BUCKETS: tuple[tuple[str, str], ...] = (
    ("Seven-Deadly-Sins", "Seven Deadly Sins"),
    ("Homewood-and-Trafalgar", "Homewood & Trafalgar"),
    ("Made-in-Abyss", "Made in Abyss"),
    ("Vagabond", "Vagabond"),
    ("NanoFtheAbove", "NanoFtheAbove"),
    ("Future-Projects", "Future Projects"),
)
RAP_BUCKET_SLUGS = frozenset(slug for slug, _ in RAP_BUCKETS)
STUDY_STATUSES = ("published", "in-progress", "queued")
THEORY_CATEGORIES = (
    "General / Subsubsection Introduction",
    "Conservation Law & Continuity Principle",
    "First-Principles Derivation",
    "Mathematical & Physical Framework",
    "Economic & Strategic Equilibrium",
    "Historical & Conceptual Synthesis",
)
APPLICATION_DOMAINS = (
    "Energy & Grid Infrastructure",
    "Economic & Regulatory Policy",
    "Software & Data Systems",
    "Nanotechnology & Materials",
    "Human Performance & Biomechanics",
    "General Engineering Application",
)
TODO_PRIORITIES = ("high", "medium", "low")
TODO_STATUSES = ("done", "in-progress", "planned")
VOICE_CHANNELS = ("Journal", "Podcast", "Study Memo", "Freestyle")
REABS_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS study_queue (
    id TEXT PRIMARY KEY,
    parent_id TEXT,
    created_on TEXT NOT NULL,
    title TEXT NOT NULL,
    atlas_path TEXT NOT NULL,
    question TEXT NOT NULL,
    dataset TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('published', 'in-progress', 'queued')),
    study_route TEXT,
    paper_route TEXT,
    clicks INTEGER NOT NULL DEFAULT 0,
    chart_types TEXT NOT NULL DEFAULT 'auto',
    linkages TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS theory_queue (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    atlas_path TEXT NOT NULL,
    secondary_paths TEXT NOT NULL DEFAULT '',
    governing_equation TEXT NOT NULL DEFAULT '',
    scope_prompt TEXT NOT NULL,
    doc_url TEXT NOT NULL DEFAULT '',
    gemini_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('published', 'in-progress', 'queued')),
    linkages TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS applications_queue (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    domain TEXT NOT NULL,
    title TEXT NOT NULL,
    atlas_path TEXT NOT NULL,
    secondary_paths TEXT NOT NULL DEFAULT '',
    theory_id TEXT NOT NULL DEFAULT '',
    system_design TEXT NOT NULL,
    societal_benefit TEXT NOT NULL,
    doc_url TEXT NOT NULL DEFAULT '',
    gemini_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('published', 'in-progress', 'queued')),
    linkages TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS whiteboard_themes (
    id TEXT PRIMARY KEY,
    month_label TEXT NOT NULL,
    week_of TEXT NOT NULL,
    track TEXT NOT NULL CHECK (track IN ('S&E', 'B&E')),
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    equation_latex TEXT NOT NULL DEFAULT '',
    atlas_paths TEXT NOT NULL,
    linked_ids TEXT NOT NULL DEFAULT '',
    idea_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('active', 'upcoming', 'completed'))
);

CREATE TABLE IF NOT EXISTS wishlist_todos (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('high', 'medium', 'low')),
    atlas_path TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('done', 'in-progress', 'planned')),
    linkages TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS rap_lyrics (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    bucket TEXT NOT NULL,
    title TEXT NOT NULL,
    bars TEXT NOT NULL,
    theme_cue TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('draft', 'recorded', 'published'))
);

CREATE TABLE IF NOT EXISTS voice_notes (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('Journal', 'Podcast', 'Study Memo', 'Freestyle')),
    title TEXT NOT NULL,
    duration_seconds INTEGER NOT NULL CHECK (duration_seconds >= 0),
    audio_format TEXT NOT NULL,
    transcript TEXT NOT NULL,
    summary TEXT NOT NULL,
    atlas_path TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('processed', 'queued'))
);

CREATE TABLE IF NOT EXISTS site_traffic (
    ip_index TEXT PRIMARY KEY,
    masked_ip TEXT NOT NULL,
    role TEXT NOT NULL,
    visits INTEGER NOT NULL DEFAULT 1,
    study_clicks INTEGER NOT NULL DEFAULT 0,
    top_section TEXT NOT NULL,
    last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reabs_reminders (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    title TEXT NOT NULL,
    urgency TEXT NOT NULL CHECK (urgency IN ('High', 'Medium', 'Low')),
    schedule_text TEXT NOT NULL,
    days_of_week TEXT NOT NULL,
    time_of_day TEXT NOT NULL,
    phone_number TEXT NOT NULL DEFAULT '',
    phone_source TEXT NOT NULL DEFAULT 'direct',
    reasoning TEXT NOT NULL,
    default_email TEXT NOT NULL DEFAULT 'l2mcgrat@uwaterloo.ca',
    extra_emails TEXT NOT NULL DEFAULT '',
    sms_enabled INTEGER NOT NULL DEFAULT 1,
    reminders_enabled INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'muted')),
    completed_on TEXT,
    hours_spent REAL NOT NULL DEFAULT 0.0,
    start_on TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS gemini_mappings (
    id TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    title TEXT NOT NULL,
    atlas_path TEXT NOT NULL,
    intent TEXT NOT NULL,
    summary TEXT NOT NULL,
    takeaways TEXT NOT NULL DEFAULT '',
    linkages TEXT NOT NULL DEFAULT '',
    source_doc TEXT NOT NULL DEFAULT 'Gemini_Interests_Log.txt',
    status TEXT NOT NULL DEFAULT 'mapped'
);
""".strip()

DEFAULT_SEED: dict[str, Any] = {
    "schemaVersion": 2,
    "updatedOn": "2026-10-29",
    "studyQueue": [
        {
            "id": "ST-01-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "The AI Iceberg Index: Sector & Role Exposure Across North America",
            "atlasPath": "Business-and-Economics/Macroeconomics/Economic-Growth",
            "question": (
                "How much of the wage economy is exposed to AI beneath the visible tech surface "
                "(MIT / Oak Ridge Project Iceberg: 2.2% visible vs. 11.7% submerged), how do occupational "
                "roles break down inside the 12 major NAICS industries, and how does exposure shift across "
                "regional economies?"
            ),
            "dataset": "MIT / ORNL Project Iceberg (151M workers, 923 occupations, 32k skills) + BLS OES / StatCan NAICS sector matrices",
            "status": "published",
            "studyRoute": "Business-and-Economics/Macroeconomics/Economic-Growth/index.html",
            "paperRoute": "Business-and-Economics/Macroeconomics/Economic-Growth/Paper/index.html",
            "clicks": 38,
            "chartTypes": "stacked_column,horizontal_bar",
            "linkages": "ST-08-00,ST-09-00,Business-and-Economics/Emerging-Industries/Artificial-Intelligence",
            "notes": "First end-to-end Workbench test study: interactive regional map, 12-industry x 6-role matrix, and compiled LaTeX PDF.",
        },
        {
            "id": "ST-02-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "2026 Alberta Referendum: All 10 Ballot Questions & Demographic Vote Anatomy",
            "atlasPath": "Business-and-Economics/Law-and-Policy/Public-Policy",
            "question": (
                "Why did Alberta voters pass all 5 non-constitutional immigration/voter-ID questions, reject "
                "all 4 constitutional amendments, and vote 74.95% to 25.05% to remain in Canada — and how did "
                "age, region, party coalition, and identity attachment divide the vote?"
            ),
            "dataset": "Elections Alberta Oct 19, 2026 count (>2.07M ballots) + Abacus Data (n=1,021) + Research Co. exit & pre-vote polls (n=811, n=601)",
            "status": "published",
            "studyRoute": "Business-and-Economics/Law-and-Policy/Public-Policy/index.html",
            "paperRoute": "Business-and-Economics/Law-and-Policy/Public-Policy/Paper/index.html",
            "clicks": 31,
            "chartTypes": "horizontal_bar,pie_donut",
            "linkages": "ST-09-00,RL-03,Business-and-Economics/Macroeconomics/Fiscal-Policy",
            "notes": "Second Workbench study: compares ballot categories, regional/age/party splits, and voter motives with a compiled LaTeX PDF.",
        },
        {
            "id": "ST-03-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "First to Four Basketball — Leverage & Run-Distribution Study",
            "atlasPath": "Sports-and-Entertainment/Series-Hub/Analytics",
            "question": "Which challenge wins carry the highest conditional series-clinch swing, and how do streak lengths compare with a stationary coin-flip baseline?",
            "dataset": "records/basketball/series.json (13 series, 73 rounds) + upcoming Series 14+ logs",
            "status": "queued",
            "studyRoute": "Sports-and-Entertainment/Series-Hub/Analytics/index.html",
            "paperRoute": None,
            "clicks": 14,
            "chartTypes": "histogram,line",
            "linkages": "Sports-and-Entertainment/Sports-Analytics/Predictions-and-Results",
            "notes": "Queued for the JimmyHighRoller-style deep dive once the next series batch is logged.",
        },
        {
            "id": "ST-04-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "Primer-Style Evolutionary & Market Agent Simulations",
            "atlasPath": "Science-and-Engineering/Computer-Science/Simulations",
            "question": "How do replicator dynamics and spatial resource limits shift cooperative vs. hawkish equilibria in small populations?",
            "dataset": "Synthetic agent trajectories + phase_lab simulation runner",
            "status": "queued",
            "studyRoute": None,
            "paperRoute": None,
            "clicks": 19,
            "chartTypes": "line,sankey",
            "linkages": "TH-03,ST-06-00,Business-and-Economics/Microeconomics/Game-Theory",
            "notes": "Planned interactive simulation branch with downloadable parameter seeds.",
        },
        {
            "id": "ST-05-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "Sodium Battery Technology",
            "atlasPath": "Science-and-Engineering/Chemistry/Electrochemistry",
            "question": (
                "How does sodium-ion battery chemistry compare to lithium-ion at the elemental and electrochemical level, "
                "why do those differences arise from the periodic table, and how will grid-scale sodium batteries be "
                "deployed to prevent massive blackout power events once manufactured at scale?"
            ),
            "dataset": "ANL BatPaC v5.1 (2025) + NREL ATB Utility-Scale BESS + USGS Mineral Commodity Summaries (2025-2026) + IEA Global EV & Battery Outlook",
            "status": "published",
            "studyRoute": "Science-and-Engineering/Chemistry/Electrochemistry/index.html",
            "paperRoute": "Science-and-Engineering/Chemistry/Electrochemistry/Paper/index.html",
            "clicks": 27,
            "chartTypes": "horizontal_bar,line",
            "linkages": "TH-01,AP-01,ST-11-00,Science-and-Engineering/Chemistry/Physical-Chemistry",
            "notes": "Added from mobile Workbench queue and promoted to canonical Electrochemistry dashboard + Tectonic PDF.",
        },
        {
            "id": "ST-06-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "Gas Price Collusion",
            "atlasPath": "Business-and-Economics/Microeconomics/Game-Theory",
            "question": (
                "Study which countries have gas prices that are much higher than cost, and see if companies are few "
                "and colluding to keep prices high. Go over Game Theory incentives as to why certain industries would "
                "do this and others wouldn't."
            ),
            "dataset": "IEA Energy Prices & Taxes + Germany MTS-K (Assad et al. 2024 JPE) + WA FuelWatch (Byrne & de Roos 2019 AER) + UK CMA (2023-2025) + NRCan / CNE",
            "status": "published",
            "studyRoute": "Business-and-Economics/Microeconomics/Game-Theory/index.html",
            "paperRoute": "Business-and-Economics/Microeconomics/Game-Theory/Paper/index.html",
            "clicks": 29,
            "chartTypes": "horizontal_bar,line",
            "linkages": "TH-02,AP-02,ST-09-00",
            "notes": "Published via Gemini 4 Argon + Pandas: interactive 12-country pump price decomposition, Rockets & Feathers ECM, repeated Bertrand supergame inspector, and compiled LaTeX PDF.",
        },
        {
            "id": "ST-07-00",
            "parentId": None,
            "createdOn": "2026-10-25",
            "title": "Calorie Intake & Deficit vs. Weightlifting Strength Rate-of-Change",
            "atlasPath": "Overall-Performance/Athletics/Weightlifting",
            "question": (
                "Do my lifting numbers, top-set Epley 1RM, 10+/12+ rep-target progression, and session-over-session "
                "rate of strength increase (d(Volume)/dt and d(1RM)/dt) go up or down based on same-day and lagged "
                "7-day moving-average calorie intake, protein grams, and net caloric deficit on my own site?"
            ),
            "dataset": "Internal Site Data: records/athletics/weightlifting/Weightlifting_Log.txt + records/health/diet/Diet_and_Calorie_Tracking.txt + Sleep_and_Dream_Log.txt",
            "status": "queued",
            "studyRoute": "Overall-Performance/Athletics/Weightlifting/index.html",
            "paperRoute": None,
            "clicks": 11,
            "chartTypes": "clustered_column,line,box_whisker",
            "linkages": "AP-03,VN-02,Overall-Performance/Health/Diet",
            "notes": "Queued cross-section study using internal site athletics + calorie tracking logs once additional training weeks accumulate.",
        },
        {
            "id": "ST-08-00",
            "parentId": None,
            "createdOn": "2026-10-26",
            "title": "AI Cost & Compute Economics: Token Inference Deflation, Training Capex & Test-Time Reasoning Scaling",
            "atlasPath": "Business-and-Economics/Emerging-Industries/Artificial-Intelligence",
            "question": (
                "How rapidly are AI inference token costs ($/1M tokens) deflating relative to frontier pre-training cluster "
                "capex ($M) and data-center energy (Wh/query), and how do Sparse MoE, Multi-head Latent Attention (MLA), "
                "open-weight models, and test-time reasoning tokens reshape enterprise AI unit economics?"
            ),
            "dataset": "Epoch AI Compute & Price Trends (2023–2026) + Artificial Analysis API Benchmarks + Stanford HAI AI Index + Google AI Studio / OpenAI / Anthropic / DeepSeek Pricing & Technical Reports",
            "status": "published",
            "studyRoute": "Business-and-Economics/Emerging-Industries/Artificial-Intelligence/index.html",
            "paperRoute": "Business-and-Economics/Emerging-Industries/Artificial-Intelligence/Paper/index.html",
            "clicks": 24,
            "chartTypes": "horizontal_bar,line,sankey",
            "linkages": "ST-01-00,Business-and-Economics/Macroeconomics/Economic-Growth",
            "notes": "Published via Gemini 4 Argon + Pandas: 8-model inference deflation & capex matrix, 6-layer infrastructure bottleneck inspector, cascade routing simulation, and compiled LaTeX PDF.",
        },
        {
            "id": "ST-09-00",
            "parentId": None,
            "createdOn": "2026-10-27",
            "title": "Taxes on Generations over Time Periods",
            "atlasPath": "Business-and-Economics/Macroeconomics/Fiscal-Policy",
            "question": (
                "Using Real Dollars and Normalizing for Population Distribution, how much has the Tax Burden and Tax Rewards "
                "(in terms of how much benefits have been recieved from taxes by age group) fell on each generation? Track how "
                "different taxes have varied over the years too, I want plots of that AS WELL AS the other plots you WERE ALREADY "
                "GOING TO GENERATE, like sales tax, income tax, property tax, taxes on alcohol, gas, etc and factor in how much "
                "those affect different generations during different time periods factoring in stuff even as minute as average "
                "commute times (I want data and visuals for how different generations have different average commutes) affecting "
                "the carbon tax, vape tax targetting younger generations, property taxes impacting older generations. Everything."
            ),
            "dataset": "Statistics Canada DHEA (Tables 36-10-0587-01 & 36-10-0588-01, 1999–2025) + Survey of Household Spending (SHS) + Census/LFS Commuting Supplements + CTNS Nicotine Survey + CIHI NHEX (1975–2025) + PBO Carbon & Excise Reports",
            "status": "published",
            "studyRoute": "Business-and-Economics/Macroeconomics/Fiscal-Policy/index.html",
            "paperRoute": "Business-and-Economics/Macroeconomics/Fiscal-Policy/Paper/index.html",
            "clicks": 33,
            "chartTypes": "horizontal_bar,stacked_column,line",
            "linkages": "ST-01-00,ST-02-00,ST-06-00,Business-and-Economics/Law-and-Policy/Public-Policy",
            "notes": "Executed on Mobile via Gemini 4 Argon (20,079 tokens) & promoted to multi-plot Fiscal Policy dashboard (3 SVG plots: Tax Burden vs Rewards, Tax Instrument Mix over Time, and Commute Duration vs Fuel/Carbon/Vape/Property Tax) + Tectonic PDF.",
        },
        {
            "id": "ST-10-00",
            "parentId": None,
            "createdOn": "2026-10-28",
            "title": "Automotive Recall Comparison",
            "atlasPath": "Business-and-Economics/Key-Performance-Indicators/Customer-Metrics",
            "question": (
                "How to the total amount of recalls compare between different automotive companies, the severity of each recall "
                "should be part of a stacked column chart. Total cost and total customer loss from each."
            ),
            "dataset": "USDOT / NHTSA Safety Recalls Flat Files & Annual Reports (49 CFR Part 573, DataHub mu99-t4jn, 2024–2025) + Transport Canada MVSA Recalls + SEC 10-K / IFRS Warranty Reserve Filings (Warranty Week 2025–2026) + JD Power Brand Loyalty (2025) & Reynolds Defection Report (2026)",
            "status": "published",
            "studyRoute": "Business-and-Economics/Key-Performance-Indicators/Customer-Metrics/index.html",
            "paperRoute": None,
            "clicks": 18,
            "chartTypes": "stacked_column,clustered_column,sankey",
            "linkages": "ST-06-00,Business-and-Economics/Key-Performance-Indicators/Financial-Metrics",
            "notes": "Executed via Gemini 4 Argon (13,660 tokens): Stacked Column Chart of Recall Severity by OEM (High-Severity Physical vs. Moderate Mechanical vs. OTA/Software), Dual-Axis Cost ($B) & Customer Defection Loss (k buyers), and Sankey Defect-to-Churn Flow.",
        },
        {
            "id": "ST-11-00",
            "parentId": None,
            "createdOn": "2026-10-29",
            "title": "Temperature Patterns",
            "atlasPath": "Science-and-Engineering/Chemistry/Physical-Chemistry",
            "question": (
                "I want to see the medium to long term temperature swings that occur in different regions between (timewise) local "
                "maxima and minima for highs and low temperatures recorded for each day. I'm curious how much humidty plays a role "
                "in these temperature swings so i've outline a few different regions. I would want line plots and box and whisker "
                "plots showing temperature for every day of this year for a few key locations around the world (Barrie Ontario, "
                "Vancouver BC, Dublin Ireland, Rio de Janeiro Brazil, Dubai UAE, etc), and Box and Whisker plots containing data "
                "from 20 or more areas within a 200km radius of each of these locations for each month of the year up until "
                "November 1st. My plans later on is to build some theory as to why this happens and understand the applications "
                "that could be used for weather control and storm prevention if that is even something that's possible to geoengineer around."
            ),
            "dataset": "NOAA GHCNd v3.31 (248 stations across 200 km buffers) + ECMWF ERA5 Hourly Reanalysis + Environment & Climate Change Canada (ECCC) + Met Éireann + INMET Brazil + WMO WIGOS (Jan 1 – Nov 1, 2026)",
            "status": "published",
            "studyRoute": "Science-and-Engineering/Chemistry/Physical-Chemistry/index.html",
            "paperRoute": None,
            "clicks": 22,
            "chartTypes": "line,box_whisker,radar",
            "linkages": "TH-04,AP-04,ST-05-00,Science-and-Engineering/Physics/Thermodynamics",
            "notes": "Executed via Gemini 4 Argon (16,144 tokens): Daily High/Low & Synoptic Extrema Line Plots (Jan 1–Nov 1 across Barrie, Vancouver, Dublin, Rio & Dubai), Monthly 200 km Spatial Box-and-Whisker Plots (≥20 stations per hub), Psychrometric Radar Profile, and linked Theory (TH-04) & Storm-Prevention Geoengineering Application (AP-04).",
        },
    ],
    "theoryQueue": [
        {
            "id": "TH-01",
            "createdOn": "2026-10-25",
            "category": "General / Subsubsection Introduction",
            "title": "Electrochemical Potentials, Nernstian Equilibria & Alkali Intercalation From First Principles",
            "atlasPath": "Science-and-Engineering/Chemistry/Electrochemistry",
            "scopePrompt": "Introduce Electrochemistry from scratch: Gibbs free energy, chemical potentials, the Nernst equation, Butler-Volmer overpotentials, and Period 2 vs. Period 3 alkali intercalation.",
            "status": "published",
            "linkages": "ST-05-00,AP-01",
            "notes": "Integrated into Mental Map § 1.3.3 and the Electrochemistry destination.",
        },
        {
            "id": "TH-02",
            "createdOn": "2026-10-25",
            "category": "General / Subsubsection Introduction",
            "title": "Non-Cooperative Game Theory, Nash Equilibria & Infinitely Repeated Oligopoly Supergames",
            "atlasPath": "Business-and-Economics/Microeconomics/Game-Theory",
            "scopePrompt": "Introduce Game Theory from scratch: strategic-form games, Bertrand vs. Cournot competition, folk theorems, grim-trigger SPNE thresholds, and monitoring lags.",
            "status": "published",
            "linkages": "ST-06-00,AP-02,ST-04-00",
            "notes": "Integrated into Mental Map § 2.2.4 and the Game Theory destination.",
        },
        {
            "id": "TH-03",
            "createdOn": "2026-10-25",
            "category": "First-Principles Derivation",
            "title": "Replicator Dynamics, Evolutionary Stability & Spatial Resource Games",
            "atlasPath": "Science-and-Engineering/Computer-Science/Simulations",
            "scopePrompt": "Derive the replicator differential equation from discrete generational payoffs and connect ESS conditions to spatial agent simulations.",
            "status": "queued",
            "linkages": "ST-04-00,TH-02",
            "notes": "Pairs with ST-04-00 Primer-style simulation study.",
        },
        {
            "id": "TH-04",
            "createdOn": "2026-10-29",
            "category": "Mathematical & Physical Framework",
            "title": "Clausius-Clapeyron Vapor Pressure, Brunt Infrared Continuum Emissivity & Bowen-Ratio Boundary-Layer Energy Partitioning",
            "atlasPath": "Science-and-Engineering/Chemistry/Physical-Chemistry",
            "secondaryPaths": "Science-and-Engineering/Physics/Thermodynamics",
            "governingEquation": r"\frac{de_s}{dT} = \frac{L_v e_s}{R_v T^2}, \qquad \beta = \frac{H}{LE}",
            "scopePrompt": "Derive why specific humidity q (g/kg) and Bowen ratio β = H/LE—rather than relative humidity RH—govern diurnal temperature range (DTR) and multi-day baroclinic Rossby-wave temperature swings via Clausius-Clapeyron latent enthalpy and 8–12 μm H2O continuum back-radiation.",
            "status": "published",
            "linkages": "ST-11-00,AP-04,Science-and-Engineering/Physics/Thermodynamics",
            "notes": "Extrapolated from ST-11-00 (Temperature Patterns) into Physical Chemistry & Mental Map § 1.3.1.",
        },
        {
            "id": "TH-05",
            "createdOn": "2026-11-22",
            "category": "Conservation Law & Continuity Principle",
            "title": "Boundaries, Surfaces & the Continuity Equation (Spatial and Temporal Conservation)",
            "atlasPath": "Science-and-Engineering/Mathematics/Calculus-and-Vectors",
            "secondaryPaths": "Career-and-Education/Educational-Favourites/Continuum-Mechanics,Science-and-Engineering/Physics/Electromagnetism,Science-and-Engineering/Physics/Quantum-Mechanics,Science-and-Engineering/Physics/Thermodynamics",
            "governingEquation": r"\frac{d}{dt} \iiint_{V} \rho \, dV = -\oiint_{S} \vec{J} \cdot d\vec{S} \iff \frac{\partial \rho}{\partial t} + \nabla \cdot \vec{J} = 0",
            "scopePrompt": "Unify spatial boundaries (closed control surfaces S bounding volume V) and temporal boundaries (initial-to-final state horizons) through the integral and differential Continuity Equation: mass & momentum flux in Continuum Mechanics, charge conservation in Electromagnetism, probability current in Quantum Mechanics, and heat/species transport in Thermodynamics.",
            "status": "in-progress",
            "linkages": "WB-01",
            "notes": "November 2026 Whiteboard Theme (S&E · Week of Nov 23, 2026) — cross-links 5 3rd-layer subsections.",
        },
        {
            "id": "TH-06",
            "createdOn": "2026-11-22",
            "category": "Economic & Strategic Equilibrium",
            "title": "AI Capability Frontiers, Task Substitution & Macroeconomic Stability",
            "atlasPath": "Business-and-Economics/Emerging-Industries/Artificial-Intelligence",
            "secondaryPaths": "Business-and-Economics/Macroeconomics/Business-Cycles,Business-and-Economics/Macroeconomics/Economic-Growth,Business-and-Economics/Macroeconomics/Monetary-Policy,Business-and-Economics/Macroeconomics/Fiscal-Policy",
            "governingEquation": r"\Delta Y_t = A_t F(K_t, L_{\text{comp},t} + \sigma_{\text{AI}} C_{\text{AI},t}), \qquad \text{Stability} \propto \frac{\text{Wage Reallocation Rate}}{\text{Task Displacement Velocity}}",
            "scopePrompt": "Separate empirical labor datasets from core macroeconomic theory: model when rapid AI capability scaling acts as a stabilizing productivity dividend vs. a destabilizing aggregate-demand and occupational-transition shock across Business Cycles, Economic Growth, Monetary Policy, and Fiscal Policy.",
            "status": "in-progress",
            "linkages": "WB-02,ST-01-00,ST-08-00,ST-09-00",
            "notes": "November 2026 Whiteboard Theme (B&E · Week of Nov 23, 2026) — cross-links 5 3rd-layer subsections.",
        },
    ],
    "applicationsQueue": [
        {
            "id": "AP-01",
            "createdOn": "2026-10-25",
            "domain": "Energy & Grid Infrastructure",
            "title": "Grid-Scale Sodium-Ion BESS Architecture for Polar-Vortex Blackout Prevention",
            "atlasPath": "Science-and-Engineering/Chemistry/Electrochemistry",
            "systemDesign": "4-to-12 hour utility substation battery banks using Polyanionic NFPP / Prussian White cells with dual Al collectors and 0 V safe maintenance.",
            "societalBenefit": "Prevents catastrophic winter heating blackouts at −20°C to −35°C without lithium or copper supply bottlenecks.",
            "status": "published",
            "linkages": "ST-05-00,TH-01",
            "notes": "Live in Electrochemistry (ST-05-00) and Mental Map § 1.3.3.",
        },
        {
            "id": "AP-02",
            "createdOn": "2026-10-25",
            "domain": "Economic & Regulatory Policy",
            "title": "Consumer Fuel-Price Portals vs. Algorithmic Collusion Guardrails",
            "atlasPath": "Business-and-Economics/Microeconomics/Game-Theory",
            "systemDesign": "Design asymmetric disclosure rules (delayed bulk API feeds + maverick club station licensing) that help consumers search without giving oligopolists 0-second retaliation feeds.",
            "societalBenefit": "Compresses 25–28 c/L oligopoly fuel markups toward the 12 c/L competitive benchmark, saving households billions annually.",
            "status": "published",
            "linkages": "ST-06-00,TH-02",
            "notes": "Live in Game Theory (ST-06-00) and Mental Map § 2.2.4.",
        },
        {
            "id": "AP-03",
            "createdOn": "2026-10-25",
            "domain": "Human Performance & Biomechanics",
            "title": "Autoregulated Progressive Overload Under a Caloric Deficit",
            "atlasPath": "Overall-Performance/Athletics/Weightlifting",
            "systemDesign": "Combine daily TDEE/consumption logs with 10+ and 12+ rep-target thresholds to time deloads and carbohydrate refeeds.",
            "societalBenefit": "Preserves lean muscle mass and central nervous system recovery during sustained fat-loss phases.",
            "status": "queued",
            "linkages": "ST-07-00,VN-02",
            "notes": "Pairs with ST-07-00 Calorie vs. Lifting progression study.",
        },
        {
            "id": "AP-04",
            "createdOn": "2026-10-29",
            "domain": "General Engineering Application",
            "title": "Mesoscale Albedo, Bowen-Ratio Irrigation & Marine Cloud Brightening Geoengineering for Convective Storm Prevention",
            "atlasPath": "Science-and-Engineering/Chemistry/Physical-Chemistry",
            "systemDesign": "Couple surface albedo augmentation (Δα ≥ +0.12) with upwind Bowen-ratio irrigation (β < 0.8) and 100–300 nm sea-salt Marine Cloud Brightening to thicken Convective Inhibition (CIN) without raising equivalent potential temperature θ_e or CAPE.",
            "societalBenefit": "Mitigates extreme urban heatwaves by 1.8–3.2°C and suppresses severe supercell/flash-flood convective initiation across 50–200 km corridors.",
            "status": "published",
            "linkages": "ST-11-00,TH-04,Science-and-Engineering/Physics/Thermodynamics",
            "notes": "Extrapolated from ST-11-00 (Temperature Patterns) into Physical Chemistry.",
        },
    ],
    "siteTraffic": [
        {"ipIndex": "IP#OWNER", "maskedIp": "Owner / Desktop & Mobile", "role": "Admin / Owner", "visits": 94, "studyClicks": 82, "topSection": "Workbench & Business/Economics", "lastSeen": "2026-10-25"},
        {"ipIndex": "IP#7F3A (142.114.*.*)", "maskedIp": "142.114.*.* (Waterloo / ON)", "role": "Mobile Session", "visits": 38, "studyClicks": 34, "topSection": "Electrochemistry & Mental Map", "lastSeen": "2026-10-25"},
        {"ipIndex": "IP#C419 (24.84.*.*)", "maskedIp": "24.84.*.* (Western Canada)", "role": "Visitor", "visits": 21, "studyClicks": 19, "topSection": "Public Policy (Alberta Referendum)", "lastSeen": "2026-10-25"},
        {"ipIndex": "IP#9B02 (172.56.*.*)", "maskedIp": "172.56.*.* (US / Northeast)", "role": "Visitor", "visits": 16, "studyClicks": 14, "topSection": "Macroeconomics (AI Iceberg)", "lastSeen": "2026-10-25"},
        {"ipIndex": "IP#4E8D (99.224.*.*)", "maskedIp": "99.224.*.* (Toronto / ON)", "role": "Visitor", "visits": 12, "studyClicks": 9, "topSection": "Athletics & Smash Bros", "lastSeen": "2026-10-24"},
    ],
    "wishlistTodos": [
        {
            "id": "TD-01",
            "createdOn": "2026-10-25",
            "title": "Launch direct Workbench subpage (Workbench/index.html) with 4 database tables & mobile capture forms",
            "category": "Database",
            "priority": "high",
            "atlasPath": "Language-and-Programming/Coding-Projects/Relational-Database-Development",
            "status": "done",
            "notes": "Backed by SQLite (records/workbench/workbench.db) + JSON/CSV exports and GitHub Mobile issue/patch bridge.",
        },
        {
            "id": "TD-02",
            "createdOn": "2026-10-25",
            "title": "Hybrid Google Drive / local log sync with zero-token rule repair + single-line Gemini fallback",
            "category": "Automation",
            "priority": "high",
            "atlasPath": "Overall-Performance/Athletics",
            "status": "done",
            "notes": "python -B -m site_content.log_sync repairs common paste slips deterministically before touching any API tokens.",
        },
        {
            "id": "TD-03",
            "createdOn": "2026-10-25",
            "title": "Publish Macroeconomics AI Iceberg Index study, interactive regional sector map & LaTeX PDF",
            "category": "Studies",
            "priority": "high",
            "atlasPath": "Business-and-Economics/Macroeconomics/Economic-Growth",
            "status": "done",
            "notes": "Hosted at Macroeconomics/Economic-Growth with compiled PDF at Macroeconomics/Economic-Growth/Paper.",
        },
        {
            "id": "TD-04",
            "createdOn": "2026-10-25",
            "title": "Publish October 2026 Alberta Referendum 10-question & demographic vote study + LaTeX PDF",
            "category": "Studies",
            "priority": "high",
            "atlasPath": "Business-and-Economics/Law-and-Policy/Public-Policy",
            "status": "done",
            "notes": "Hosted at Law-and-Policy/Public-Policy with compiled PDF at Law-and-Policy/Public-Policy/Paper.",
        },
        {
            "id": "TD-05",
            "createdOn": "2026-10-25",
            "title": "Connect Cloudflare Worker + D1 / Supabase insert endpoint for 1-tap mobile saves without Git commits",
            "category": "Database",
            "priority": "medium",
            "atlasPath": "Language-and-Programming/Coding-Projects/Database-Exploration",
            "status": "in-progress",
            "notes": "Browser forms already emit the exact JSON payload and fall back to localStorage + GitHub Mobile.",
        },
        {
            "id": "TD-06",
            "createdOn": "2026-10-18",
            "title": "Redact start pin and street names from Tempo1.png and add to the Running dashboard",
            "category": "Athletics",
            "priority": "medium",
            "atlasPath": "Overall-Performance/Athletics/Running",
            "status": "planned",
            "notes": "Original screenshot is git-ignored until redacted like interval_track_1.png.",
        },
        {
            "id": "TD-07",
            "createdOn": "2026-10-04",
            "title": "Log timed 5x50 m, 10x50 m and 5x100 m swim sets once pool-safe watch arrives",
            "category": "Athletics",
            "priority": "low",
            "atlasPath": "Overall-Performance/Athletics/Swimming",
            "status": "planned",
            "notes": "Keep distance-only sessions intact and add set-window split columns.",
        },
    ],
    "rapLyrics": [
        {
            "id": "RL-01",
            "createdOn": "2026-10-25",
            "bucket": "Homewood-and-Trafalgar",
            "title": "Iceberg Underneath (Post-Workout Bar)",
            "bars": (
                "Two percent above the water, ninety-eight in the dark,\n"
                "They only count the lightning when the server catches a spark.\n"
                "Every ledger in the tower got a ghost in the sheet,\n"
                "I'm running tempo up the Escarpment just to measure the beat."
            ),
            "themeCue": "Automation, unseen leverage, late-night training",
            "status": "draft",
        },
        {
            "id": "RL-02",
            "createdOn": "2026-10-25",
            "bucket": "Vagabond",
            "title": "Cold Air, High NEAT",
            "bars": (
                "Sixteen thousand steps before the sun clears the frost,\n"
                "Count the deficit in chalk dust, never count what it cost.\n"
                "Plate loaded to the collar, twelve reps on the bar,\n"
                "Keep the notebook in the gym bag where the blueprints are."
            ),
            "themeCue": "Discipline, October cut, self-reliance",
            "status": "draft",
        },
        {
            "id": "RL-03",
            "createdOn": "2026-10-25",
            "bucket": "Future-Projects",
            "title": "Ballot Box / Fault Line",
            "bars": (
                "Ten questions on the paper, three-to-one on the stay,\n"
                "Half the room wants a megaphone, half wants a way.\n"
                "Draw the border in the oil sand, draw it in the poll,\n"
                "Everybody wants the leverage till you tally the toll."
            ),
            "themeCue": "Civic fracture, leverage vs. exit",
            "status": "draft",
        },
    ],
    "voiceNotes": [
        {
            "id": "VN-01",
            "createdOn": "2026-10-25",
            "channel": "Study Memo",
            "title": "Weekend Architecture Note: Workbench + GitHub Mobile Studies",
            "durationSeconds": 94,
            "audioFormat": "webm/opus (browser recorder) or m4a/wav upload",
            "transcript": (
                "Post-workout note: set up a single Workbench subpage where I can drop a study idea with its dataset, "
                "log wishlist site changes, capture spontaneous rap bars into the right project bucket, or record a "
                "voice memo that gets transcribed into the journal and podcast queue. Test the whole pipeline with two "
                "real studies: the AI Iceberg Index across industries and roles, and the October 19 Alberta referendum "
                "breakdown by demographic."
            ),
            "summary": "Defines the four-table Workbench schema and the two flagship Macroeconomics / Public Policy studies.",
            "atlasPath": "Language-and-Programming/Coding-Projects/Relational-Database-Development",
            "status": "processed",
        },
        {
            "id": "VN-02",
            "createdOn": "2026-10-25",
            "channel": "Journal",
            "title": "Training & Recovery Check-In (Week 3 of October Cut)",
            "durationSeconds": 68,
            "audioFormat": "wav (44.1 kHz mono PCM)",
            "transcript": (
                "BMR is locked at 2050 kcal for October with high NEAT from walking and cold weather keeping daily burn "
                "around 3,400 kcal. Hitting 10+ and 12+ rep targets on Bent Over Rows and Barbell Curls while keeping "
                "the weekly deficit right around 4,000 kcal."
            ),
            "summary": "Cross-links October calorie balance (~577 kcal/day average deficit) with lifting rep-target progression.",
            "atlasPath": "Overall-Performance/Health/Diet",
            "status": "processed",
        },
    ],
    "reabsReminders": [
        {
            "id": "RB-01",
            "createdOn": "2026-10-29",
            "title": "Contact Manulife Financial Regarding TFSA Setup",
            "urgency": "Medium",
            "scheduleText": "2pm Mon, Wed, Thurs",
            "daysOfWeek": "Mon,Wed,Thu",
            "timeOfDay": "14:00",
            "phoneNumber": "1-888-790-4387",
            "phoneSource": "google-gemini",
            "reasoning": "I want to be able to pull money out later in the future that I've forgetable put away over time, and also this provides me an easier way to save money unconciously.",
            "defaultEmail": "l2mcgrat@uwaterloo.ca",
            "extraEmails": "",
            "smsEnabled": 1,
            "remindersEnabled": 1,
            "status": "active",
            "completedOn": None,
            "hoursSpent": 0.0,
        },
        {
            "id": "RB-02",
            "createdOn": "2026-10-29",
            "title": "Contact HCM AR and Payroll Regarding Missed Overtime",
            "urgency": "High",
            "scheduleText": "8am Mon, Thurs",
            "daysOfWeek": "Mon,Thu",
            "timeOfDay": "08:00",
            "phoneNumber": "N/A",
            "phoneSource": "na",
            "reasoning": "I want to understand why my 6hrs overtime for Oct 19th to 23rd was not included in my pay, and also understand the whole process for approving overtime and why this wasn't done automatically this time.",
            "defaultEmail": "l2mcgrat@uwaterloo.ca",
            "extraEmails": "",
            "smsEnabled": 1,
            "remindersEnabled": 1,
            "status": "active",
            "completedOn": None,
            "hoursSpent": 0.0,
        },
        {
            "id": "RB-03",
            "createdOn": "2026-10-29",
            "title": "Barrie Recycling and Waste Corp",
            "urgency": "Low",
            "scheduleText": "3pm Mon-Fri",
            "daysOfWeek": "Mon,Tue,Wed,Thu,Fri",
            "timeOfDay": "15:00",
            "phoneNumber": "705-792-6557",
            "phoneSource": "direct",
            "reasoning": "Nima wants me to have bins and I want to look proper cause he's my new buddy.",
            "defaultEmail": "l2mcgrat@uwaterloo.ca",
            "extraEmails": "",
            "smsEnabled": 1,
            "remindersEnabled": 1,
            "status": "active",
            "completedOn": None,
            "hoursSpent": 0.0,
        },
    ],
    "whiteboardThemes": [
        {
            "id": "WB-01",
            "monthLabel": "November 2026",
            "weekOf": "2026-11-23",
            "track": "S&E",
            "title": "Boundaries, Surfaces & the Continuity Equation",
            "subtitle": "Spatial AND Temporal",
            "equationLatex": r"\frac{d}{dt} \iiint_{V} \rho \, dV = -\oiint_{S} \vec{J} \cdot d\vec{S}",
            "atlasPaths": "Science-and-Engineering/Mathematics/Calculus-and-Vectors,Career-and-Education/Educational-Favourites/Continuum-Mechanics,Science-and-Engineering/Physics/Electromagnetism,Science-and-Engineering/Physics/Quantum-Mechanics,Science-and-Engineering/Physics/Thermodynamics",
            "linkedIds": "TH-05",
            "ideaNotes": "Explore how spatial boundaries (closed surfaces S enclosing control volume V) and temporal boundaries (rate of accumulation vs. initial/final horizons) turn a single integral balance into the backbone of Vector Calculus, Continuum Mechanics, Electromagnetism, Quantum probability current, and Thermodynamic flux.",
            "status": "active",
        },
        {
            "id": "WB-02",
            "monthLabel": "November 2026",
            "weekOf": "2026-11-23",
            "track": "B&E",
            "title": "AI Capabilities & Economic Stability",
            "subtitle": "Capability Scaling vs. Macro Equilibrium",
            "equationLatex": "",
            "atlasPaths": "Business-and-Economics/Emerging-Industries/Artificial-Intelligence,Business-and-Economics/Macroeconomics/Business-Cycles,Business-and-Economics/Macroeconomics/Economic-Growth,Business-and-Economics/Macroeconomics/Monetary-Policy,Business-and-Economics/Macroeconomics/Fiscal-Policy",
            "linkedIds": "TH-06,ST-01-00,ST-08-00",
            "ideaNotes": "Connect Gemini chats and theoretical mechanisms on frontier AI capability curves to macroeconomic stability: when task substitution outpaces labor reabsorption, how wage share, deflationary compute shocks, fiscal stabilizers, and monetary policy respond.",
            "status": "active",
        },
    ],
}


def _migrate_atlas_path(path: str) -> str:
    """Normalize legacy Gaming-and-Performance-Log and Western-Productions paths to the new Atlas layout."""
    if not path:
        return path
    if path in NODES:
        return path
    if path == "Gaming-and-Performance-Log":
        return "Overall-Performance"
    if path.startswith("Gaming-and-Performance-Log/Smash-Bros"):
        return "Sports-and-Entertainment/Gaming/Smash-Bros"
    if path.startswith("Gaming-and-Performance-Log/Steam"):
        return "Sports-and-Entertainment/Gaming/Steam"
    if path.startswith("Gaming-and-Performance-Log/Nintendo"):
        return "Sports-and-Entertainment/Gaming/Nintendo"
    if path.startswith("Gaming-and-Performance-Log/"):
        cand = "Overall-Performance/" + path.split("/", 1)[1]
        if cand in NODES:
            return cand
    if path.startswith("Sports-and-Entertainment/Western-Productions"):
        return "Sports-and-Entertainment/Gaming"
    return path


def _migrate_route(route: str | None) -> str | None:
    if not route:
        return route
    if route.startswith("Gaming-and-Performance-Log/Athletics/"):
        return "Overall-Performance/" + route.split("/", 1)[1]
    if route.startswith("Gaming-and-Performance-Log/Health/"):
        return "Overall-Performance/" + route.split("/", 1)[1]
    if route.startswith("Gaming-and-Performance-Log/Smash-Bros/"):
        return "Sports-and-Entertainment/Gaming/Smash-Bros/" + route.split("Smash-Bros/", 1)[1]
    return route


def validate_workbench(data: dict[str, Any]) -> dict[str, Any]:
    """Validate every table row against the site outline and allowed enums."""
    if set(RAP_PAGES) != RAP_BUCKET_SLUGS:
        raise ValueError("RAP_BUCKETS must match catalog.RAP_PAGES keys.")
    studies = [
        {
            "parentId": None,
            "chartTypes": "auto",
            "linkages": "",
            **row,
            "atlasPath": _migrate_atlas_path(row.get("atlasPath", "")),
            "studyRoute": _migrate_route(row.get("studyRoute")),
            "clicks": int(row.get("clicks", 0)),
        }
        for row in data.get("studyQueue", [])
    ]
    theory = []
    for row in data.get("theoryQueue", DEFAULT_SEED["theoryQueue"]):
        primary_t = _migrate_atlas_path(row.get("atlasPath", ""))
        sec_list = [_migrate_atlas_path(p) for p in parse_atlas_path_list(row.get("secondaryPaths", ""))]
        sec_clean = [p for p in sec_list if p in NODES and p != primary_t]
        item_t = {
            "secondaryPaths": "",
            "governingEquation": "",
            "docUrl": "",
            "geminiId": "",
            "linkages": "",
            **row,
            "atlasPath": primary_t,
        }
        item_t["secondaryPaths"] = ",".join(sec_clean)
        item_t["atlasPaths"] = entry_atlas_paths(item_t)
        theory.append(item_t)

    applications = []
    for row in data.get("applicationsQueue", DEFAULT_SEED["applicationsQueue"]):
        primary_a = _migrate_atlas_path(row.get("atlasPath", ""))
        sec_list_a = [_migrate_atlas_path(p) for p in parse_atlas_path_list(row.get("secondaryPaths", ""))]
        sec_clean_a = [p for p in sec_list_a if p in NODES and p != primary_a]
        item_a = {
            "secondaryPaths": "",
            "theoryId": "",
            "docUrl": "",
            "geminiId": "",
            "linkages": "",
            **row,
            "atlasPath": primary_a,
        }
        item_a["secondaryPaths"] = ",".join(sec_clean_a)
        item_a["atlasPaths"] = entry_atlas_paths(item_a)
        applications.append(item_a)

    whiteboard_themes = []
    for row in data.get("whiteboardThemes", DEFAULT_SEED["whiteboardThemes"]):
        wb_paths = [_migrate_atlas_path(p) for p in parse_atlas_path_list(row.get("atlasPaths", ""))]
        wb_valid = [p for p in wb_paths if p in NODES]
        whiteboard_themes.append({
            "subtitle": "",
            "equationLatex": "",
            "linkedIds": "",
            "ideaNotes": "",
            "status": "active",
            **row,
            "atlasPaths": ",".join(wb_valid),
            "atlasPathList": wb_valid,
        })
    traffic = data.get("siteTraffic", DEFAULT_SEED["siteTraffic"])
    todos = [
        {"linkages": "", **row, "atlasPath": _migrate_atlas_path(row.get("atlasPath", ""))}
        for row in data.get("wishlistTodos", [])
    ]
    lyrics = data.get("rapLyrics", [])
    voices = [
        {**row, "atlasPath": _migrate_atlas_path(row.get("atlasPath", ""))}
        for row in data.get("voiceNotes", [])
    ]
    # startOn (first day a reminder may fire) and updatedAt (last edit, UTC) are optional.
    reabs = [{"startOn": "", "updatedAt": "", **row} for row in data.get("reabsReminders", DEFAULT_SEED["reabsReminders"])]
    gemini_mappings = []
    for row in data.get("geminiMappings", []):
        tk = row.get("takeaways", [])
        tk_str = " || ".join(tk) if isinstance(tk, list) else str(tk or "")
        tk_list = [s.strip() for s in tk_str.split("||") if s.strip()]
        gemini_mappings.append({
            "linkages": "",
            "sourceDoc": "Gemini_Interests_Log.txt",
            "status": "mapped",
            **row,
            "atlasPath": _migrate_atlas_path(row.get("atlasPath", "")),
            "takeaways": tk_list,
            "takeawaysStr": tk_str,
        })
    seen_ids: set[str] = set()

    def check_id(raw_id: str) -> None:
        if not raw_id or raw_id in seen_ids:
            raise ValueError(f"Duplicate or empty workbench id {raw_id!r}")
        seen_ids.add(raw_id)

    for row in studies:
        check_id(row["id"])
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Study {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if row["status"] not in STUDY_STATUSES:
            raise ValueError(f"Study {row['id']} has invalid status {row['status']!r}")
    for row in theory:
        check_id(row["id"])
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Theory {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if row["status"] not in STUDY_STATUSES:
            raise ValueError(f"Theory {row['id']} has invalid status {row['status']!r}")
    for row in applications:
        check_id(row["id"])
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Application {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if row["status"] not in STUDY_STATUSES:
            raise ValueError(f"Application {row['id']} has invalid status {row['status']!r}")
    for row in todos:
        check_id(row["id"])
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Todo {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if row["priority"] not in TODO_PRIORITIES or row["status"] not in TODO_STATUSES:
            raise ValueError(f"Todo {row['id']} has invalid priority/status")
    for row in lyrics:
        check_id(row["id"])
        if row["bucket"] not in RAP_BUCKET_SLUGS:
            raise ValueError(f"Lyric {row['id']} has unknown Rap bucket {row['bucket']!r}")
        if row["status"] not in ("draft", "recorded", "published"):
            raise ValueError(f"Lyric {row['id']} has invalid status {row['status']!r}")
    for row in voices:
        check_id(row["id"])
        if row["channel"] not in VOICE_CHANNELS:
            raise ValueError(f"Voice note {row['id']} has invalid channel {row['channel']!r}")
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Voice note {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if int(row["durationSeconds"]) < 0 or row["status"] not in ("processed", "queued"):
            raise ValueError(f"Voice note {row['id']} has invalid duration or status")
    for row in reabs:
        check_id(row["id"])
        if row["urgency"] not in ("High", "Medium", "Low"):
            raise ValueError(f"REABS {row['id']} has invalid urgency {row['urgency']!r}")
        if row["status"] not in ("active", "completed", "muted"):
            raise ValueError(f"REABS {row['id']} has invalid status {row['status']!r}")
        # The cloud scheduler skips a reminder it cannot read, so a typo here must stop the build.
        days = [d.strip() for d in str(row["daysOfWeek"]).split(",") if d.strip()]
        if not days or any(d not in REABS_DAYS for d in days):
            raise ValueError(f"REABS {row['id']} has unreadable daysOfWeek {row['daysOfWeek']!r}")
        clock = str(row["timeOfDay"])
        if len(clock) != 5 or clock[2] != ":" or not (clock[:2] + clock[3:]).isdigit() or clock[:2] > "23" or clock[3:] > "59":
            raise ValueError(f"REABS {row['id']} has unreadable timeOfDay {row['timeOfDay']!r}; use HH:MM")
        if row["startOn"]:
            date.fromisoformat(row["startOn"])
    for row in gemini_mappings:
        check_id(row["id"])
        if row["atlasPath"] not in NODES:
            raise ValueError(f"Gemini mapping {row['id']} references unknown atlas node {row['atlasPath']!r}")
        if row["intent"] not in VALID_INTENTS:
            raise ValueError(f"Gemini mapping {row['id']} has invalid intent {row['intent']!r}")
    for row in whiteboard_themes:
        check_id(row["id"])
        if row["track"] not in ("S&E", "B&E"):
            raise ValueError(f"Whiteboard theme {row['id']} has invalid track {row['track']!r}")
        if row["status"] not in ("active", "upcoming", "completed"):
            raise ValueError(f"Whiteboard theme {row['id']} has invalid status {row['status']!r}")
        if not row["atlasPathList"]:
            raise ValueError(f"Whiteboard theme {row['id']} needs at least one valid Atlas path")

    summary = {
        "studies": len(studies),
        "studiesPublished": sum(s["status"] == "published" for s in studies),
        "studiesQueued": sum(s["status"] != "published" for s in studies),
        "studyClicksTotal": sum(int(s.get("clicks", 0)) for s in studies),
        "theory": len(theory),
        "theoryPublished": sum(t["status"] == "published" for t in theory),
        "applications": len(applications),
        "applicationsPublished": sum(a["status"] == "published" for a in applications),
        "todos": len(todos),
        "todosDone": sum(t["status"] == "done" for t in todos),
        "todosOpen": sum(t["status"] != "done" for t in todos),
        "lyrics": len(lyrics),
        "lyricBuckets": len({r["bucket"] for r in lyrics}),
        "voiceNotes": len(voices),
        "voiceSeconds": sum(int(v["durationSeconds"]) for v in voices),
        "uniqueIpIndexes": len(traffic),
        "totalVisits": sum(int(ip.get("visits", 0)) for ip in traffic),
        "reabsTotal": len(reabs),
        "reabsActive": sum(r["status"] == "active" for r in reabs),
        "reabsCompleted": sum(r["status"] == "completed" for r in reabs),
        "reabsHoursTotal": round(sum(float(r.get("hoursSpent", 0.0)) for r in reabs), 2),
        "geminiMappings": len(gemini_mappings),
        "geminiDestinations": len({m["atlasPath"] for m in gemini_mappings}),
        "whiteboardThemes": len(whiteboard_themes),
        "theoryDestinations": len({p for t in theory for p in t.get("atlasPaths", [])}),
    }
    return {
        "schemaVersion": data.get("schemaVersion", 1),
        "updatedOn": data.get("updatedOn", "2026-10-25"),
        "rapBuckets": [{"slug": slug, "title": title, "route": f"Language-and-Programming/Rap/{slug}/index.html"}
                       for slug, title in RAP_BUCKETS],
        "voiceChannels": list(VOICE_CHANNELS),
        "theoryCategories": list(THEORY_CATEGORIES),
        "applicationDomains": list(APPLICATION_DOMAINS),
        "studyQueue": studies,
        "theoryQueue": theory,
        "applicationsQueue": applications,
        "whiteboardThemes": whiteboard_themes,
        "siteTraffic": traffic,
        "wishlistTodos": todos,
        "rapLyrics": lyrics,
        "voiceNotes": voices,
        "reabsReminders": reabs,
        "geminiMappings": gemini_mappings,
        "summary": summary,
        "schemaSql": SCHEMA_SQL,
    }


def sync_sqlite(db_path: Path, data: dict[str, Any]) -> None:
    """Materialize the validated workbench tables into a relational SQLite database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        for tbl in (
            "study_queue",
            "theory_queue",
            "applications_queue",
            "whiteboard_themes",
            "wishlist_todos",
            "rap_lyrics",
            "voice_notes",
            "site_traffic",
            "reabs_reminders",
            "gemini_mappings",
        ):
            conn.execute(f"DROP TABLE IF EXISTS {tbl}")
        conn.executescript(SCHEMA_SQL)
        conn.executemany(
            "INSERT INTO study_queue (id, parent_id, created_on, title, atlas_path, question, dataset, status, study_route, paper_route, clicks, chart_types, linkages, notes) "
            "VALUES (:id, :parentId, :createdOn, :title, :atlasPath, :question, :dataset, :status, :studyRoute, :paperRoute, :clicks, :chartTypes, :linkages, :notes)",
            data["studyQueue"],
        )
        conn.executemany(
            "INSERT INTO theory_queue (id, created_on, category, title, atlas_path, secondary_paths, governing_equation, scope_prompt, doc_url, gemini_id, status, linkages, notes) "
            "VALUES (:id, :createdOn, :category, :title, :atlasPath, :secondaryPaths, :governingEquation, :scopePrompt, :docUrl, :geminiId, :status, :linkages, :notes)",
            data["theoryQueue"],
        )
        conn.executemany(
            "INSERT INTO applications_queue (id, created_on, domain, title, atlas_path, secondary_paths, theory_id, system_design, societal_benefit, doc_url, gemini_id, status, linkages, notes) "
            "VALUES (:id, :createdOn, :domain, :title, :atlasPath, :secondaryPaths, :theoryId, :systemDesign, :societalBenefit, :docUrl, :geminiId, :status, :linkages, :notes)",
            data["applicationsQueue"],
        )
        conn.executemany(
            "INSERT INTO whiteboard_themes (id, month_label, week_of, track, title, subtitle, equation_latex, atlas_paths, linked_ids, idea_notes, status) "
            "VALUES (:id, :monthLabel, :weekOf, :track, :title, :subtitle, :equationLatex, :atlasPaths, :linkedIds, :ideaNotes, :status)",
            data["whiteboardThemes"],
        )
        conn.executemany(
            "INSERT INTO wishlist_todos (id, created_on, title, category, priority, atlas_path, status, linkages, notes) "
            "VALUES (:id, :createdOn, :title, :category, :priority, :atlasPath, :status, :linkages, :notes)",
            data["wishlistTodos"],
        )
        conn.executemany(
            "INSERT INTO rap_lyrics (id, created_on, bucket, title, bars, theme_cue, status) "
            "VALUES (:id, :createdOn, :bucket, :title, :bars, :themeCue, :status)",
            data["rapLyrics"],
        )
        conn.executemany(
            "INSERT INTO voice_notes (id, created_on, channel, title, duration_seconds, audio_format, transcript, summary, atlas_path, status) "
            "VALUES (:id, :createdOn, :channel, :title, :durationSeconds, :audioFormat, :transcript, :summary, :atlasPath, :status)",
            data["voiceNotes"],
        )
        conn.executemany(
            "INSERT INTO site_traffic (ip_index, masked_ip, role, visits, study_clicks, top_section, last_seen) "
            "VALUES (:ipIndex, :maskedIp, :role, :visits, :studyClicks, :topSection, :lastSeen)",
            data["siteTraffic"],
        )
        conn.executemany(
            "INSERT INTO reabs_reminders (id, created_on, title, urgency, schedule_text, days_of_week, time_of_day, "
            "phone_number, phone_source, reasoning, default_email, extra_emails, sms_enabled, reminders_enabled, status, completed_on, hours_spent, start_on, updated_at) "
            "VALUES (:id, :createdOn, :title, :urgency, :scheduleText, :daysOfWeek, :timeOfDay, "
            ":phoneNumber, :phoneSource, :reasoning, :defaultEmail, :extraEmails, :smsEnabled, :remindersEnabled, :status, :completedOn, :hoursSpent, :startOn, :updatedAt)",
            data["reabsReminders"],
        )
        conn.executemany(
            "INSERT INTO gemini_mappings (id, created_on, title, atlas_path, intent, summary, takeaways, linkages, source_doc, status) "
            "VALUES (:id, :createdOn, :title, :atlasPath, :intent, :summary, :takeawaysStr, :linkages, :sourceDoc, :status)",
            data["geminiMappings"],
        )
        conn.commit()


def load_workbench(root: Path) -> dict[str, Any]:
    """Load records/workbench/workbench.json (creating from DEFAULT_SEED if absent), merge Gemini log, and sync SQLite."""
    seed_file = root / SEED_PATH
    if seed_file.is_file():
        raw = json.loads(seed_file.read_text(encoding="utf-8"))
    else:
        seed_file.parent.mkdir(parents=True, exist_ok=True)
        raw = DEFAULT_SEED
        seed_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gemini_log = load_gemini_log(root)
    existing_gemini = list(raw.get("geminiMappings", []))
    existing_ids = {row.get("id") for row in existing_gemini}
    for entry in gemini_log["entries"]:
        if entry["id"] not in existing_ids:
            existing_gemini.append(entry)
    raw_merged = {**raw, "geminiMappings": existing_gemini}
    validated = validate_workbench(raw_merged)
    validated["geminiLogSource"] = gemini_log["source"]
    sync_sqlite(root / SQLITE_PATH, validated)
    return validated


def gemini_mapping_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": m["id"],
            "createdOn": m["createdOn"],
            "title": m["title"],
            "atlasPath": m["atlasPath"],
            "intent": m["intent"],
            "summary": m["summary"],
            "takeaways": m["takeawaysStr"],
            "sourceDoc": m["sourceDoc"],
            "status": m["status"],
        }
        for m in data.get("geminiMappings", [])
    ]


def workbench_rows(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Flatten the four workbench tables for CSV export."""
    return {
        "studies": [
            {
                "id": s["id"], "createdOn": s["createdOn"], "title": s["title"], "atlasPath": s["atlasPath"],
                "question": s["question"], "dataset": s["dataset"], "status": s["status"],
                "studyRoute": s["studyRoute"] or "", "paperRoute": s["paperRoute"] or "", "notes": s["notes"],
            }
            for s in data["studyQueue"]
        ],
        "todos": [dict(t) for t in data["wishlistTodos"]],
        "lyrics": [dict(r) for r in data["rapLyrics"]],
        "voice": [dict(v) for v in data["voiceNotes"]],
    }


def inspect_wav_duration(path: Path) -> int:
    """Read duration in whole seconds from a standard PCM .wav file without external deps."""
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate() or 1
        return round(handle.getnframes() / rate)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd")

    add_lyric = sub.add_parser("add-lyric", help="Append a spontaneous rap lyric entry.")
    add_lyric.add_argument("--bucket", required=True, choices=[b for b, _ in RAP_BUCKETS])
    add_lyric.add_argument("--title", required=True)
    add_lyric.add_argument("--bars", required=True)
    add_lyric.add_argument("--cue", default="")
    add_lyric.add_argument("--date", default="2026-10-25")

    add_todo = sub.add_parser("add-todo", help="Append a wishlist todo entry.")
    add_todo.add_argument("--title", required=True)
    add_todo.add_argument("--category", default="Website")
    add_todo.add_argument("--priority", default="medium", choices=TODO_PRIORITIES)
    add_todo.add_argument("--atlas-path", default="Language-and-Programming/Coding-Projects/Website-Changes")
    add_todo.add_argument("--notes", default="")
    add_todo.add_argument("--date", default="2026-10-25")

    args = parser.parse_args()
    seed_file = root / SEED_PATH
    data = load_workbench(root)
    raw = json.loads(seed_file.read_text(encoding="utf-8"))
    if args.cmd == "add-lyric":
        next_id = f"RL-{len(raw['rapLyrics']) + 1:02d}"
        raw["rapLyrics"].append({
            "id": next_id, "createdOn": args.date, "bucket": args.bucket,
            "title": args.title, "bars": args.bars, "themeCue": args.cue, "status": "draft",
        })
        seed_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        data = load_workbench(root)
        print(f"Added {next_id} to {args.bucket}")
    elif args.cmd == "add-todo":
        next_id = f"TD-{len(raw['wishlistTodos']) + 1:02d}"
        raw["wishlistTodos"].append({
            "id": next_id, "createdOn": args.date, "title": args.title, "category": args.category,
            "priority": args.priority, "atlasPath": args.atlas_path, "status": "planned", "notes": args.notes,
        })
        seed_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        data = load_workbench(root)
        print(f"Added {next_id}: {args.title}")
    else:
        s = data["summary"]
        print(f"Workbench DB synced ({SQLITE_PATH}): {s['studies']} studies, {s['todos']} todos, {s['lyrics']} lyrics, {s['voiceNotes']} voice notes")


if __name__ == "__main__":
    main()
