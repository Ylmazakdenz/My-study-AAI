# Algorithmic Marketing Agency AI Project
A multi agent system for market analysis, creative content generation, and quality review using RAG and MCP.

# Agentic Creative Agency

A multi-agent AI project for autonomous digital content production.

## Project Workflow

1. **Market Analysis Agent:** Analyzes market information and prepares a content brief.
2. **Content Generation Agent:** Produces advertising visuals and copy based on the brief.
3. **Quality Review Agent:** Evaluates brand consistency, brief alignment, and visual quality, then requests revisions when needed.

## Core Components

- **RAG:** Retrieves relevant brand guidelines, product information, and campaign requirements.
- **MCP:** Connects agents to external tools and data sources.
- **Feedback Loop:** Supports iterative content improvement through structured review.

## Research Focus

Coordination between specialized agents and evidence-based content refinement.

## Status

- **Trend analysis (`trend_analysis/`):** implemented. Fetches Google Trends (Turkey) and Wikipedia data, computes
  period-over-period and year-over-year change, writes a hand-off file for product matching and a validated local
  LLM (Ollama) interpretation. Current branch: `trend-duzeltmeler` (until merged into `main`).
- **Product matching / RAG (`product_matching/`):** in progress on the `product-matching` branch.
- Content generation, quality review, MCP integration and publishing: planned.

## Academic Context

Developed as a two-person project for the SENG360 Agentic Artificial Intelligence course.

## Modüller

| Klasör | Giriş | Çalıştırma | Çıktılar |
|---|---|---|---|
| [`trend_analysis/`](trend_analysis/README.md) | `trendpipe` komutu (`trendpipe/cli.py`) | `cd trend_analysis` → `trendpipe all` (canlı) ya da `trendpipe analyze/interpret --run …` (kayıtlı örnek) | `data/runs/<zaman>/`: `analysis.json`, `handoff.json` (ürün eşleştirme girdisi), `interpretation.md`; örnek: `trend_analysis/data/sample/20261120-212027/` |

Kurulum (macOS/Linux ve Windows PowerShell), dal seçimi ve komutların tamamı: [trend_analysis/README.md](trend_analysis/README.md).
