#!/usr/bin/env python3
"""
Step 2: PRISMA 2020 Canonical Corpus Recall, Table 1 & Three-Tier Compute Audit (N = 71)
========================================================================================
Manuscript: "Closing the Cloud-to-Edge Gap in Log-Based Root Cause Analysis with
             Lightweight Large Language Models: A Systematic Literature Review" (Innovations in Systems and Software Engineering)

Verifies against `prisma_deduplicated_corpus.json` (and optional `prisma_retrieval_metadata.json`,
automatically falling back to `archived_data_files.zip` if not yet extracted):
  1. PRISMA 2020 raw -> deduplicated record accounting (1,871 raw -> 665 duplicates -> 1,206 unique)
  2. Strict Title + Abstract + Keywords (T+A+K) Boolean verification (754/1,206) and IC4 tagging (374/1,206)
  3. Table 1 publisher/repository index breakdown (raw, duplicates, dedup, T+A+K, DB included, snowballing, total)
  4. Study-by-study direct database recall (64/71 = 90.1%) with matched API sources (GS/S2/OpenAlex), DOI & title
  5. Study-by-study backward/forward citation snowballing list (7/71) with DOI & title
  6. Venue rigor (61 peer-reviewed = 85.9%; 10 preprints = 14.1%) and Three-Tier Compute Taxonomy
     (68/71 = 95.8% Tier-0 Unconstrained Compute; 3/71 = 4.2% Tier-1 Near-Edge; 0/71 = 0.0% Tier-2 Far-Edge)

Output:
  - Detailed console audit tables
  - `prisma_audit_report.json` (machine-readable full audit report including all 64 DB + 7 snowballing studies)
"""

import json
import os
import re
import zipfile
from collections import Counter

CORPUS_JSON = "prisma_deduplicated_corpus.json"
META_JSON = "prisma_retrieval_metadata.json"
ARCHIVE_ZIP = "archived_data_files.zip"
OUTPUT_REPORT = "prisma_audit_report.json"

DATE_FROM = "2023-01-01"
DATE_TO = "2026-06-30"
SNAPSHOT_DATE = "2026-12-03"

TABLE1_BUCKETS = [
    "IEEE Xplore",
    "ACM Digital Library",
    "Springer",
    "Elsevier / ScienceDirect",
    "Wiley",
    "MDPI",
    "Other Publishers (with DOI)",
    "Other Publishers (no DOI)",
    "arXiv",
    "Zenodo",
    "Research Square",
]

CANONICAL_STUDIES_71 = [
  {
    "ref": "ref1",
    "system": "LEMON",
    "year": 2026,
    "type": "PR",
    "source_mode": "Snowb.",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tsc.2026.3679374",
    "cluster": 4,
    "tier": "E1",
    "privacy_sec": False,
    "title": "LEMON: LLM-enabled monitoring for microservices orchestration"
  },
  {
    "ref": "ref2",
    "system": "Scalable IT Tool",
    "year": 2025,
    "type": "Pre",
    "source_mode": "Snowb.",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2511.14803",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "Scalable and efficient large-scale log analysis with LLMs: An IT software support case study"
  },
  {
    "ref": "ref3",
    "system": "LINE-ADAPTER",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icpads67057.2025.11322907",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "LINEADAPTER: Parameter-efficient fine-tuning for log anomaly detection and root cause analysis"
  },
  {
    "ref": "ref4",
    "system": "LogPilot",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/ase63991.2025.00272",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "LogPilot: Intent-aware and scalable alert diagnosis for large-scale online service systems"
  },
  {
    "ref": "ref5",
    "system": "LLMA4-ITOps",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Springer",
    "doi": "10.1007/978-981-95-3346-6_36",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "LLMA4ITOps: A lightweight LLM-based multi-agent framework for IT operations and maintenance"
  },
  {
    "ref": "ref6",
    "system": "LogConfig-Localizer",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3650212.3652106",
    "cluster": 3,
    "tier": "C",
    "privacy_sec": False,
    "title": "Face it yourselves: An LLM-based two-stage strategy to localize configuration errors via logs"
  },
  {
    "ref": "ref7",
    "system": "MATMCD",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.18653/v1/2025.findings-acl.36",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Exploring Multi-Modal Data with Tool-Augmented LLM Agents for Precise Causal Discovery"
  },
  {
    "ref": "ref8",
    "system": "ScalaLog",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icassp49660.2025.10888670",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "ScalaLog: Scalable log-based failure diagnosis using LLM"
  },
  {
    "ref": "ref9",
    "system": "Agentic RCA",
    "year": 2026,
    "type": "Pre",
    "source_mode": "DB",
    "bucket": "Zenodo",
    "doi": "10.5281/zenodo.18408006",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "An agentic LLM-assisted log analysis system for MTTR reduction in cloud-native production environments"
  },
  {
    "ref": "ref10",
    "system": "LogInstruct",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tsc.2026.3656204",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "LogInstruct: Knowledge-driven instruction synthesis for enhancing LLM-based log analysis"
  },
  {
    "ref": "ref11",
    "system": "Interp. Fault Diag.",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tsc.2025.3599494",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Accurate and Interpretable Log-Based Fault Diagnosis Using Large Language Models"
  },
  {
    "ref": "ref12",
    "system": "MicroRCA-Agent",
    "year": 2025,
    "type": "Pre",
    "source_mode": "DB",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2509.15635",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "MicroRCA-Agent: Microservice root cause analysis method based on large language model agents"
  },
  {
    "ref": "ref13",
    "system": "Automated RCA",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.52783/jisem.v10i13s.2100",
    "cluster": 1,
    "tier": "S",
    "privacy_sec": False,
    "title": "LLM for automated root cause analysis in microservices architectures"
  },
  {
    "ref": "ref14",
    "system": "TrioXpert",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/ase63991.2025.00267",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "TrioXpert: An Automated Incident Management Framework for Microservice Systems"
  },
  {
    "ref": "ref15",
    "system": "mABC",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.48550/arxiv.2404.12135",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "mABC: Multi-Agent Blockchain-Inspired Collaboration for Root Cause Analysis in Micro-Services Architecture"
  },
  {
    "ref": "ref16",
    "system": "RISC-V Build RCA",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/ase63991.2025.00227",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "Root cause analysis of RISC-V build failures via LLM and MCTS reasoning"
  },
  {
    "ref": "ref17",
    "system": "RCAgent",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3627673.3680016",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": True,
    "title": "RCAgent: Cloud root cause analysis by autonomous agents with tool-augmented large language models"
  },
  {
    "ref": "ref18",
    "system": "LMTA On-Call",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/cascon62161.2024.10838171",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Augmenting automatic root-cause identification with incident alerts using LLM"
  },
  {
    "ref": "ref19",
    "system": "LoFI",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/issre62328.2024.00055",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Demystifying and Extracting Fault-Indicating Information from Logs for Failure Diagnosis"
  },
  {
    "ref": "ref20",
    "system": "R-Log",
    "year": 2025,
    "type": "Pre",
    "source_mode": "Snowb.",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2509.25987",
    "cluster": 2,
    "tier": "C",
    "privacy_sec": False,
    "title": "R-Log: Incentivizing Log Analysis Capability in LLMs via Reasoning-Based Reinforcement Learning"
  },
  {
    "ref": "ref21",
    "system": "LogSieve",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3793302.3793380",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "LogSieve: Task-Aware CI Log Reduction for Sustainable LLM-Based Analysis"
  },
  {
    "ref": "ref22",
    "system": "GPT-4 Cloud RCA",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3663529.3663846",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Automated Root Causing of Cloud Incidents Using In-Context Learning with GPT-4"
  },
  {
    "ref": "ref23",
    "system": "Agentic RCA Study",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3725783.3764388",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Between promise and pain: The reality of automating failure analysis in microservices with LLMs"
  },
  {
    "ref": "ref24",
    "system": "MA-RCA",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Springer",
    "doi": "10.1007/s40747-025-02096-0",
    "cluster": 4,
    "tier": "C",
    "privacy_sec": False,
    "title": "Leveraging multi-agent framework for root cause analysis"
  },
  {
    "ref": "ref25",
    "system": "Cluster Diagnosis",
    "year": 2024,
    "type": "Pre",
    "source_mode": "Snowb.",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2411.05349",
    "cluster": 3,
    "tier": "C",
    "privacy_sec": False,
    "title": "Enhancing cluster resilience: LLM-agent based autonomous intelligent cluster diagnosis system and evaluation framework"
  },
  {
    "ref": "ref27",
    "system": "RCACopilot",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3627703.3629553",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Automatic Root Cause Analysis via Large Language Models for Cloud Incidents"
  },
  {
    "ref": "ref28",
    "system": "LogExpert",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3639476.3639773",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "LogExpert: Log-Based Recommended Resolutions Generation Using Large Language Model"
  },
  {
    "ref": "ref30",
    "system": "TraceLM",
    "year": 2025,
    "type": "PR",
    "source_mode": "Snowb.",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icecai66283.2025.11170930",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "TraceLM: Temporal Root-Cause Analysis with Contextual Embedding Language Models"
  },
  {
    "ref": "ref31",
    "system": "GALA",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3832783.3834335",
    "cluster": 3,
    "tier": "S",
    "privacy_sec": False,
    "title": "GALA: Graph-Augmented LLM Agents for Root Cause Analysis and Incident Response in Microservices"
  },
  {
    "ref": "ref32",
    "system": "Diagnostic Agents",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3663529.3663841",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Exploring LLM-Based Agents for Root Cause Analysis"
  },
  {
    "ref": "ref33",
    "system": "Network Copilot",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icc52391.2025.11161714",
    "cluster": 3,
    "tier": "S",
    "privacy_sec": False,
    "title": "RCA Copilot: Transforming Network Data into Actionable Insights via Large Language Models"
  },
  {
    "ref": "ref34",
    "system": "RCEGen",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "MDPI",
    "doi": "10.3390/software4040029",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "RCEGen: A generative approach for automated root cause analysis using large language models (LLMs)"
  },
  {
    "ref": "ref35",
    "system": "X-Lifecycle",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3663529.3663861",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "X-Lifecycle Learning for Cloud Incident Management Using LLMs"
  },
  {
    "ref": "ref36",
    "system": "Conv. AI Agent",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icnp65844.2025.11192362",
    "cluster": 3,
    "tier": "S",
    "privacy_sec": False,
    "title": "Demo: Conversational AI agent for ML infrastructure monitoring and analysis"
  },
  {
    "ref": "ref37",
    "system": "COSMosFL",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/llm4code66737.2025.00007",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "COSMosFL: Ensemble of small language models for fault localisation"
  },
  {
    "ref": "ref38",
    "system": "TAMO",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tsc.2025.3629066",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "TAMO: Fine-Grained Root Cause Analysis via Tool-Assisted LLM Agent with Multi-Modality Observation Data in Cloud-Native Systems"
  },
  {
    "ref": "ref39",
    "system": "Dyn. Graph RCA",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/jiot.2025.3578512",
    "cluster": 4,
    "tier": "E1",
    "privacy_sec": False,
    "title": "A root cause analysis framework for IoT based on dynamic causal graphs assisted by LLMs"
  },
  {
    "ref": "ref40",
    "system": "Nissist",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.3233/faia241032",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Nissist: An Incident Mitigation Copilot Based on Troubleshooting Guides"
  },
  {
    "ref": "ref41",
    "system": "COCA",
    "year": 2025,
    "type": "Pre",
    "source_mode": "DB",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2503.23051",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "COCA: Generative root cause analysis for distributed systems with code knowledge"
  },
  {
    "ref": "ref42",
    "system": "eARCO",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3832783.3834477",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "eARCO: Efficient Automated Root Cause Analysis with Prompt Optimization"
  },
  {
    "ref": "ref43",
    "system": "DBAIOps",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.14778/3797919.3797937",
    "cluster": 3,
    "tier": "C",
    "privacy_sec": False,
    "title": "DBAIOps: A Reasoning LLM-Enhanced Database Operation and Maintenance System Using Knowledge Graphs"
  },
  {
    "ref": "ref44",
    "system": "Online Config RCA",
    "year": 2025,
    "type": "Pre",
    "source_mode": "Snowb.",
    "bucket": "Zenodo",
    "doi": "10.5281/zenodo.17352884",
    "cluster": 3,
    "tier": "S",
    "privacy_sec": False,
    "title": "LLM assisted online root-causing of misconfiguration diagnosis in enterprise computing systems"
  },
  {
    "ref": "ref45",
    "system": "Hybrid Aggregator",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3639477.3639745",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Knowledge-Aware Alert Aggregation in Large-Scale Cloud Systems: A Hybrid Approach"
  },
  {
    "ref": "ref46",
    "system": "PACE-LM",
    "year": 2023,
    "type": "Pre",
    "source_mode": "DB",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2309.05833",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "PACE-LM: Prompting and augmentation for calibrated confidence estimation with GPT-4 in cloud incident root cause analysis"
  },
  {
    "ref": "ref49",
    "system": "Inter. Diagnostic",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.2118/222033-ms",
    "cluster": 4,
    "tier": "E1",
    "privacy_sec": False,
    "title": "Harnessing generative AI for interactive system failure diagnostics: A user-centric approach to streamlined problem solving and maintenance"
  },
  {
    "ref": "ref51",
    "system": "gigiProfiler",
    "year": 2025,
    "type": "Pre",
    "source_mode": "Snowb.",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2507.06452",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "gigiProfiler: Diagnosing performance issues by uncovering application resource bottlenecks"
  },
  {
    "ref": "ref52",
    "system": "Net. Failure Loc.",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3718958.3750505",
    "cluster": 3,
    "tier": "C",
    "privacy_sec": False,
    "title": "Towards LLM-based failure localization in production-scale networks"
  },
  {
    "ref": "ref53",
    "system": "Cloud Incident GPT-3",
    "year": 2023,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icse48619.2023.00149",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Recommending Root-Cause and Mitigation Steps for Cloud Incidents Using Large Language Models"
  },
  {
    "ref": "ref54",
    "system": "LasRCA",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3691620.3695475",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "The Potential of One-Shot Failure Root Cause Analysis: Collaboration of the Large Language Model and Small Classifier"
  },
  {
    "ref": "ref55",
    "system": "LLM4MST",
    "year": 2024,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/ispa63168.2024.00241",
    "cluster": 1,
    "tier": "S",
    "privacy_sec": False,
    "title": "Power Microservices Troubleshooting by Pretrained Language Model with Multi-Source Data"
  },
  {
    "ref": "ref56",
    "system": "Flow-of-Action",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3701716.3715225",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Flow-of-Action: SOP Enhanced LLM-Based Multi-Agent System for Root Cause Analysis"
  },
  {
    "ref": "ref57",
    "system": "ThinkFL",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3789262",
    "cluster": 1,
    "tier": "S",
    "privacy_sec": False,
    "title": "ThinkFL: Self-Refining Failure Localization for Microservice Systems via Reinforcement Fine-Tuning"
  },
  {
    "ref": "ref58",
    "system": "InsightAI",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/cain66642.2025.00012",
    "cluster": 2,
    "tier": "C",
    "privacy_sec": True,
    "title": "InsightAI: Root Cause Analysis in Large Log Files with Private Data Using Large Language Model"
  },
  {
    "ref": "ref59",
    "system": "AetherLog",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/issre66568.2025.00019",
    "cluster": 2,
    "tier": "C",
    "privacy_sec": False,
    "title": "AetherLog: Log-Based Root Cause Analysis by Integrating Large Language Models with Knowledge Graphs"
  },
  {
    "ref": "ref60",
    "system": "LogSage",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/ase63991.2025.00310",
    "cluster": 2,
    "tier": "C",
    "privacy_sec": False,
    "title": "LogSage: An LLM-Based Framework for CI/CD Failure Detection and Remediation with Industrial Validation"
  },
  {
    "ref": "ref61",
    "system": "CrashStack-FT",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/icst62969.2025.10988982",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": False,
    "title": "Fault Localization via Fine-Tuning Large Language Models with Mutation Generated Stack Traces"
  },
  {
    "ref": "ref62",
    "system": "FailSense",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/wintechcon66724.2025.11429997",
    "cluster": 2,
    "tier": "S",
    "privacy_sec": True,
    "title": "FailSense: LLM-Augmented Semantic Framework for Automated Root Cause Analysis in SSD Firmware Validation"
  },
  {
    "ref": "ref63",
    "system": "IoT-TextDiag",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/iot69654.2025.11297608",
    "cluster": 4,
    "tier": "S",
    "privacy_sec": False,
    "title": "Automated Fault Diagnosis in IoT Systems Through Semantic Analysis of Long-Form Textual Data"
  },
  {
    "ref": "ref64",
    "system": "Hy-LIFT",
    "year": 2025,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "MDPI",
    "doi": "10.3390/computers14120551",
    "cluster": 3,
    "tier": "S",
    "privacy_sec": False,
    "title": "Hybrid LLM-Assisted Fault Diagnosis Framework for 5G/6G Networks Using Real-World Logs"
  },
  {
    "ref": "ref65",
    "system": "AIOpsDoom / Shield",
    "year": 2025,
    "type": "Pre",
    "source_mode": "DB",
    "bucket": "arXiv",
    "doi": "10.48550/arxiv.2508.06394",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": True,
    "title": "When AIOps Become \"AI Oops\": Subverting LLM-Driven IT Operations via Telemetry Manipulation"
  },
  {
    "ref": "ref66",
    "system": "Telecom MAS-SLM",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/iccworkshops63917.2026.11586230",
    "cluster": 3,
    "tier": "C",
    "privacy_sec": False,
    "title": "Leveraging Multi-Agent System (MAS) and Fine-Tuned Small Language Models (SLMs) for Automated Telecom Network Troubleshooting"
  },
  {
    "ref": "ref67",
    "system": "LocaleXpert",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tsc.2026.3676262",
    "cluster": 1,
    "tier": "S",
    "privacy_sec": False,
    "title": "LLM-Enhanced Failure Localization in Microservices: Integrating Multi-Modal Data and Expert Interpretation"
  },
  {
    "ref": "ref68",
    "system": "RCAFlow",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Other Publishers (with DOI)",
    "doi": "10.1609/aaai.v40i1.36991",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "RCAFlow: A Workflow-Informed Hierarchical Planning Multi-Agent System for Root Cause Analysis"
  },
  {
    "ref": "ref69",
    "system": "SpecRCA",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3786582.3786803",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Hypothesize-Then-Verify: Speculative Root Cause Analysis for Microservices with Pathwise Parallelism"
  },
  {
    "ref": "ref70",
    "system": "OScope",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3786583.3786852",
    "cluster": 2,
    "tier": "C",
    "privacy_sec": False,
    "title": "When LLMs Listen to Experts: Accurate Failure Diagnosis in Operating Systems"
  },
  {
    "ref": "ref71",
    "system": "AMER-RCL",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3786583.3786853",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Agentic Memory Enhanced Recursive Reasoning for Root Cause Localization in Microservices"
  },
  {
    "ref": "ref72",
    "system": "RCA Reasoning Fail.",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3793655.3793732",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Stalled, Biased, and Confused: Uncovering Reasoning Failures in LLMs for Cloud-Based Root Cause Analysis"
  },
  {
    "ref": "ref73",
    "system": "MetaRCA",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "ACM Digital Library",
    "doi": "10.1145/3797069",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "MetaRCA: A Generalizable Root Cause Analysis Framework for Cloud-Native Systems Powered by Meta Causal Knowledge"
  },
  {
    "ref": "ref74",
    "system": "Praxis",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/dsn69566.2026.00021",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Praxis: Integrating Program Analysis with Observability for Root-Cause Analysis"
  },
  {
    "ref": "ref75",
    "system": "RCLAgent",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "IEEE Xplore",
    "doi": "10.1109/tdsc.2026.3706572",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "Toward In-Depth Root Cause Localization for Microservices with Multi-Agent Recursion-of-Thought"
  },
  {
    "ref": "ref76",
    "system": "LATS-RCA",
    "year": 2026,
    "type": "PR",
    "source_mode": "DB",
    "bucket": "Springer",
    "doi": "10.1007/978-3-032-36590-3_14",
    "cluster": 1,
    "tier": "C",
    "privacy_sec": False,
    "title": "LATS-RCA: Language Agent Tree Search for Root Cause Analysis in Microservices"
  }
]

# Preprint-to-peer-reviewed canonicalization mappings (12 promotions verified prior to Dec 3, 2026 snapshot)
ALT_DOIS = {
    "ref7":  ["10.48550/arxiv.2412.13667"],
    "ref14": ["10.48550/arxiv.2506.10043"],
    "ref15": ["10.48550/arxiv.2404.12135"],
    "ref19": ["10.48550/arxiv.2409.13561"],
    "ref21": ["10.48550/arxiv.2601.20148"],
    "ref22": ["10.48550/arxiv.2401.13810"],
    "ref31": ["10.48550/arxiv.2508.12472"],
    "ref33": ["10.48550/arxiv.2507.03224"],
    "ref38": ["10.48550/arxiv.2504.20462"],
    "ref40": ["10.48550/arxiv.2402.17531"],
    "ref42": ["10.48550/arxiv.2504.11505"],
    "ref43": ["10.48550/arxiv.2508.01136"],
}

# Normalized-title fallbacks for Google Scholar entries lacking structured DOI metadata
ALT_TITLE_SUBSTRS = {
    "ref19": "demystifyingandextractingfaultindicatinginformationfromlogs",
    "ref41": "cocagenerativerootcauseanalysisfordistributedsystemswithcodeknowledge",
    "ref75": "indepthrootcauselocalizationformicroserviceswithmultiagentrecursion",
}

# ==============================================================================
# BOOLEAN VERIFICATION & IC4 EDGE/EFFICIENCY PRIORITY TAGGING (Section 2.1 & 2.3)
# ==============================================================================
G1_TERMS = [
    "Root Cause Analysis", "root-cause analysis", "root cause", "root-cause",
    "root causing", "root-causing", "root cause identification", "RCA",
    "failure diagnosis", "fault diagnosis", "failure analysis",
    "fault localization", "fault localisation", "failure localization",
    "incident diagnosis", "incident management", "incident mitigation",
    "troubleshooting", "causal discovery", "cluster diagnosis",
    "recommended resolutions", "performance issues", "resource bottlenecks",
    "monitoring and analysis",
]

G2_TERMS = [
    "log", "logs", "software logs", "system logs", "log data", "log analysis",
    "execution trace", "execution traces", "traces", "alerts",
    "telemetry", "observability", "cloud incidents", "microservice", "microservices",
    "observation data", "troubleshooting guides", "misconfiguration",
    "IT operations", "ML infrastructure", "Defects4J",
]

G3_TERMS = [
    "large language model", "large language models", "LLM", "LLMs",
    "lightweight LLM", "lightweight LLMs", "lLLM", "lLLMs",
    "small language model", "small language models", "SLM", "SLMs",
    "contextual embedding language model", "contextual embedding language models",
    "GPT-4", "DeepSeek", "conversational AI agent",
]

IC4_PRIORITY_TERMS = [
    "edge", "on-device", "embedded", "endpoint", "resource-constrained", "lightweight",
    "SLM", "SLMs", "efficient", "efficiency", "scalable", "quantization",
    "PEFT", "LoRA", "QLoRA", "adapter", "fine-tuning", "finetuning",
    "pruning", "filtering", "compression", "RAG", "in-context learning",
    "compact", "low-latency",
]


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _compile_term_patterns(terms):
    pats = []
    for t in terms:
        parts = re.split(r"[\s\-]+", t.strip().lower())
        pat = r"\b" + r"[\s\-]+".join(re.escape(p) for p in parts) + r"\b"
        pats.append(re.compile(pat, re.I))
    return pats


_G1_PATS = _compile_term_patterns(G1_TERMS)
_G2_PATS = _compile_term_patterns(G2_TERMS)
_G3_PATS = _compile_term_patterns(G3_TERMS)
_IC4_PATS = _compile_term_patterns(IC4_PRIORITY_TERMS)


def load_json_artifact(filename: str, required: bool = True):
    """Loads JSON from CWD, `Archived Data Files/`, or directly inside `archived_data_files.zip`."""
    local_candidates = [
        filename,
        os.path.join("Archived Data Files", filename),
    ]
    for path in local_candidates:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f), path

    if os.path.exists(ARCHIVE_ZIP):
        with zipfile.ZipFile(ARCHIVE_ZIP, "r") as zf:
            for member in zf.namelist():
                if member.endswith("/" + filename) or member == filename:
                    data = json.loads(zf.read(member).decode("utf-8"))
                    return data, f"{ARCHIVE_ZIP}::{member}"

    if required:
        raise FileNotFoundError(
            f"Missing '{filename}'. Run 01_retrieve_and_deduplicate.py first or keep '{ARCHIVE_ZIP}' in this folder."
        )
    return None, None


def audit_tak_and_ic4(corpus):
    """Verifies Title+Abstract+Keywords Boolean match (G1 AND G2 AND G3) and IC4 priority tagging."""
    verified_tak = 0
    ic4_priority = 0
    for rec in corpus:
        blob = " ".join([
            rec.get("title") or "",
            rec.get("abstract") or "",
            " ".join(rec.get("keywords") or []),
        ])
        c_ok = (
            any(p.search(blob) for p in _G1_PATS)
            and any(p.search(blob) for p in _G2_PATS)
            and any(p.search(blob) for p in _G3_PATS)
        )
        i_ok = c_ok and any(p.search(blob) for p in _IC4_PATS)
        rec["verified_tak_core"] = c_ok
        rec["ic4_priority"] = i_ok
        if c_ok:
            verified_tak += 1
        if i_ok:
            ic4_priority += 1
    return verified_tak, ic4_priority


def main():
    corpus, corpus_src = load_json_artifact(CORPUS_JSON, required=True)
    meta, meta_src = load_json_artifact(META_JSON, required=False)

    verified_tak_count, ic4_priority_count = audit_tak_and_ic4(corpus)

    # Build lookup indices for study-level provenance matching
    doi_to_recs = {}
    ntitle_recs = []
    for rec in corpus:
        d = (rec.get("doi") or "").lower().strip()
        if d:
            doi_to_recs.setdefault(d, []).append(rec)
        nt = norm_title(rec.get("title"))
        if nt:
            ntitle_recs.append((nt, rec))

    source_order = ["Google Scholar", "Semantic Scholar", "OpenAlex"]
    db_matched_studies = []
    snowballing_studies = []

    for st in CANONICAL_STUDIES_71:
        rk = st["ref"]
        canon_doi = st["doi"].lower().strip()
        alt_doi_list = [d.lower().strip() for d in ALT_DOIS.get(rk, [])]

        matched_recs = []
        match_method = None

        if canon_doi and canon_doi in doi_to_recs:
            matched_recs.extend(doi_to_recs[canon_doi])
            match_method = "Canonical DOI"

        for ad in alt_doi_list:
            if ad and ad in doi_to_recs:
                matched_recs.extend(doi_to_recs[ad])
                if match_method is None:
                    match_method = "Preprint DOI (canonicalized)"

        if not matched_recs and rk in ALT_TITLE_SUBSTRS:
            sub = ALT_TITLE_SUBSTRS[rk]
            for nt, rec in ntitle_recs:
                if sub in nt:
                    matched_recs.append(rec)
                    match_method = "Normalized Title"

        if matched_recs:
            raw_sources = set()
            for mr in matched_recs:
                for src in mr.get("sources") or []:
                    raw_sources.add(src)
            ordered_sources = [s for s in source_order if s in raw_sources] + sorted(
                s for s in raw_sources if s not in source_order
            )
            db_matched_studies.append({
                "ref": rk,
                "system": st["system"],
                "year": st["year"],
                "type": st["type"],
                "tier": st["tier"],
                "cluster": st["cluster"],
                "doi": st["doi"],
                "title": st["title"],
                "canonical_bucket": st["bucket"],
                "matched_sources": ordered_sources,
                "match_method": match_method,
                "raw_corpus_bucket": matched_recs[0].get("table1_bucket", ""),
            })
        else:
            snowballing_studies.append({
                "ref": rk,
                "system": st["system"],
                "year": st["year"],
                "type": st["type"],
                "tier": st["tier"],
                "cluster": st["cluster"],
                "doi": st["doi"],
                "title": st["title"],
                "canonical_bucket": st["bucket"],
            })

    # Build Table 1 Publisher / Repository Breakdown
    dedup_bucket_counts = Counter(r.get("table1_bucket") for r in corpus)
    tak_bucket_counts = Counter(r.get("table1_bucket") for r in corpus if r.get("verified_tak_core"))
    ic4_bucket_counts = Counter(r.get("table1_bucket") for r in corpus if r.get("ic4_priority"))
    db_inc_bucket_counts = Counter(s["canonical_bucket"] for s in db_matched_studies)
    snow_bucket_counts = Counter(s["canonical_bucket"] for s in snowballing_studies)
    raw_bucket_counts = (meta or {}).get("raw_bucket_counts") or {}

    table1_breakdown = {}
    for bkt in TABLE1_BUCKETS:
        ident = raw_bucket_counts.get(bkt)
        after_dedup = dedup_bucket_counts.get(bkt, 0)
        db_inc = db_inc_bucket_counts.get(bkt, 0)
        snow_inc = snow_bucket_counts.get(bkt, 0)
        table1_breakdown[bkt] = {
            "identified_raw": ident,
            "duplicates_removed": (ident - after_dedup) if isinstance(ident, int) else None,
            "after_dedup_raw_bucket": after_dedup,
            "verified_tak": tak_bucket_counts.get(bkt, 0),
            "ic4_priority": ic4_bucket_counts.get(bkt, 0),
            "included_database_canonical": db_inc,
            "included_snowballing_canonical": snow_inc,
            "total_included_canonical": db_inc + snow_inc,
        }

    # Sensitivity, Tier, Year & Security Metrics (Table 2)
    pr_studies = [s for s in CANONICAL_STUDIES_71 if s["type"] == "PR"]
    pre_studies = [s for s in CANONICAL_STUDIES_71 if s["type"] == "Pre"]
    tier_full = Counter(s["tier"] for s in CANONICAL_STUDIES_71)
    tier_pr = Counter(s["tier"] for s in pr_studies)
    year_full = Counter(s["year"] for s in CANONICAL_STUDIES_71)
    source_hit_counts = Counter(
        src for s in db_matched_studies for src in s["matched_sources"]
    )

    report = {
        "publication_window": f"{DATE_FROM} to {DATE_TO}",
        "snapshot_date": SNAPSHOT_DATE,
        "corpus_source": corpus_src,
        "source_raw_counts": (meta or {}).get("source_raw_counts"),
        "total_identified_raw": (meta or {}).get("total_identified_raw"),
        "duplicates_removed": (meta or {}).get("duplicates_removed"),
        "deduplicated_records_screened": len(corpus),
        "verified_tak_boolean_count": verified_tak_count,
        "ic4_edge_efficiency_tagged_count": ic4_priority_count,
        "total_included_primary_studies": len(CANONICAL_STUDIES_71),
        "database_matched_count": len(db_matched_studies),
        "direct_database_recall_pct": round(len(db_matched_studies) / len(CANONICAL_STUDIES_71) * 100, 1),
        "snowballing_count": len(snowballing_studies),
        "peer_reviewed_count": len(pr_studies),
        "peer_reviewed_pct": round(len(pr_studies) / len(CANONICAL_STUDIES_71) * 100, 1),
        "preprint_count": len(pre_studies),
        "preprint_pct": round(len(pre_studies) / len(CANONICAL_STUDIES_71) * 100, 1),
        "deployment_tiers_full": {
            "C": tier_full.get("C", 0),
            "S": tier_full.get("S", 0),
            "E1": tier_full.get("E1", 0),
            "E2": tier_full.get("E2", 0),
        },
        "deployment_tiers_peer_reviewed": {
            "C": tier_pr.get("C", 0),
            "S": tier_pr.get("S", 0),
            "E1": tier_pr.get("E1", 0),
            "E2": tier_pr.get("E2", 0),
        },
        "tier0_unconstrained_full_pct": round((tier_full["C"] + tier_full["S"]) / len(CANONICAL_STUDIES_71) * 100, 1),
        "tier0_unconstrained_pr_pct": round((tier_pr["C"] + tier_pr["S"]) / len(pr_studies) * 100, 1),
        "tier2_far_edge_count": tier_full.get("E2", 0),
        "year_distribution": dict(sorted(year_full.items())),
        "explicit_privacy_security_count": sum(1 for s in CANONICAL_STUDIES_71 if s["privacy_sec"]),
        "db_recall_by_search_engine": {s: source_hit_counts.get(s, 0) for s in source_order},
        "table1_index_breakdown": table1_breakdown,
        "database_matched_studies": db_matched_studies,
        "snowballing_studies": snowballing_studies,
    }

    with open(OUTPUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # ==========================================================================
    # CONSOLE AUDIT REPORT
    # ==========================================================================
    print("=" * 96)
    print("PRISMA 2020 CANONICAL CORPUS AUDIT REPORT (N = 71 | Cut-off: 2026-06-30 | Snapshot: 2026-12-03)")
    print("=" * 96)
    print(f"Loaded corpus : {corpus_src} ({len(corpus):,} unique records)")
    if meta:
        sc = meta["source_raw_counts"]
        print(
            f"Raw retrieval : {meta['total_identified_raw']:,} records "
            f"(OpenAlex: {sc.get('OpenAlex', 0)}, Semantic Scholar: {sc.get('Semantic Scholar', 0)}, "
            f"Google Scholar: {sc.get('Google Scholar', 0)}) -> -{meta['duplicates_removed']} duplicates"
        )
    print(f"Boolean audit : {verified_tak_count:,} / {len(corpus):,} verified T+A+K | {ic4_priority_count:,} IC4 edge/efficiency tagged")
    print(
        f"Direct recall : {len(db_matched_studies)} / {len(CANONICAL_STUDIES_71)} ({report['direct_database_recall_pct']}%) "
        f"| Snowballing: +{len(snowballing_studies)} | Total included: {len(CANONICAL_STUDIES_71)}"
    )
    print(
        f"Engine recall : OpenAlex={source_hit_counts.get('OpenAlex', 0)}, "
        f"Semantic Scholar={source_hit_counts.get('Semantic Scholar', 0)}, "
        f"Google Scholar={source_hit_counts.get('Google Scholar', 0)} (out of {len(db_matched_studies)} DB matches)"
    )
    print(
        f"Venue rigor   : {len(pr_studies)} Peer-Reviewed ({report['peer_reviewed_pct']}%) "
        f"+ {len(pre_studies)} Preprints/Repos ({report['preprint_pct']}%)"
    )
    print(
        f"Compute tiers : Tier-0 Unconstrained = {tier_full['C'] + tier_full['S']}/71 ({report['tier0_unconstrained_full_pct']}%; "
        f"Cloud={tier_full['C']}, Server={tier_full['S']}) | Tier-1 Near-Edge = {tier_full['E1']}/71 (4.2%) "
        f"| Tier-2 Far-Edge = {tier_full.get('E2', 0)}/71 (0.0%)"
    )
    print(
        f"PR sensitivity: Tier-0 Unconstrained = {tier_pr['C'] + tier_pr['S']}/61 ({report['tier0_unconstrained_pr_pct']}%) "
        f"| Tier-1 = {tier_pr['E1']}/61 (4.9%) | Tier-2 = {tier_pr.get('E2', 0)}/61 (0.0%)"
    )
    print(f"Years (N=71)  : {dict(sorted(year_full.items()))} | Explicit Privacy/Security Eval: {report['explicit_privacy_security_count']}/71")

    print("\n--- TABLE 1: PUBLISHER & REPOSITORY BREAKDOWN ---")
    print(f"{'Publisher / Repository':30s} | {'Ident.':>6s} | {'Dedup*':>6s} | {'T+A+K':>5s} | {'DB Inc':>6s} | {'Snowb.':>6s} | {'Total':>5s}")
    print("-" * 82)
    for bkt in TABLE1_BUCKETS:
        row = table1_breakdown[bkt]
        id_s = f"{row['identified_raw']:6d}" if isinstance(row["identified_raw"], int) else "   N/A"
        print(
            f"{bkt:30s} | {id_s} | {row['after_dedup_raw_bucket']:6d} | {row['verified_tak']:5d} | "
            f"{row['included_database_canonical']:6d} | {row['included_snowballing_canonical']:6d} | {row['total_included_canonical']:5d}"
        )
    print("(*Dedup column reflects pre-promotion raw API buckets; canonicalized post-promotion totals are in Table 1 & Excel.)")

    print(f"\n--- DATABASE-MATCHED PRIMARY STUDIES ({len(db_matched_studies)} / 71 = {report['direct_database_recall_pct']}%) ---")
    for idx, s in enumerate(db_matched_studies, 1):
        srcs = ", ".join(s["matched_sources"])
        print(
            f"  {idx:2d}. [{s['ref']:5s}] {s['system']:21s} ({s['year']} {s['type']:3s} | {s['tier']:2s}) "
            f"| {s['canonical_bucket']:27s} | {srcs}"
        )
        print(f"      DOI: {s['doi']}  ({s['match_method']}) — {s['title']}")

    print(f"\n--- BACKWARD / FORWARD CITATION SNOWBALLING STUDIES ({len(snowballing_studies)} / 71) ---")
    for idx, s in enumerate(snowballing_studies, 1):
        print(
            f"  {idx:2d}. [{s['ref']:5s}] {s['system']:21s} ({s['year']} {s['type']:3s} | {s['tier']:2s}) "
            f"| {s['canonical_bucket']:27s} | DOI: {s['doi']}"
        )
        print(f"      {s['title']}")

    print(f"\n-> Saved full machine-readable audit report to {OUTPUT_REPORT}")


if __name__ == "__main__":
    main()
