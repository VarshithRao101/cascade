# 09 — UI Specification ("CASCADE Studio")

## 1. Goal
A local chat app that looks premium and shows the system *thinking*. The user pastes an API key, chats as usual, and watches each request flow through CASCADE: the score dial, the chosen tier, verification, escalation, and certificate state. It doubles as the demo for the paper, patent, and pitch.

## 2. Tech choice (proposed, D-012 pending)
- **Web app served locally by the CASCADE server**: React + Vite + TypeScript + Tailwind + Framer Motion, with Recharts for dashboards.
- Built into `src/certcascade/server/static/` and served at `http://127.0.0.1:8787`.
- Later options: a Tauri desktop wrapper (Windows `.exe`), or a PWA. An Android APK via Capacitor only if the owner still wants it. All of these reuse the same web build.
- Streaming uses Server-Sent Events for tokens and trace events.

## 3. Design language
**Theme:** gold on black, with graphite and gray surfaces. "Luxury instrument panel", not "gamer RGB".

| Token | Value | Use |
|---|---|---|
| `--bg` | #0A0A0B | App background |
| `--surface-1` | #121214 | Panels |
| `--surface-2` | #1B1B1F | Cards, inputs |
| `--line` | #2A2A30 | Borders, dividers |
| `--text` | #EDEDED | Primary text |
| `--text-dim` | #9A9AA2 | Secondary text |
| `--gold` | #D4AF37 | Primary accent, active stage |
| `--gold-bright` | #F5C542 | Highlights, focus ring, score needle |
| `--gold-deep` | #8C6D1F | Pressed states, gradients |
| `--ok` | #3FB68B | Certified |
| `--warn` | #E0A43A | Provisional / low-assurance |
| `--bad` | #E05A4F | Revoked / failed verification |

- Light mode is optional later (cream #F7F3E8 background, gold-deep accents). Dark is the default.
- Typography: Inter (UI) and JetBrains Mono (numbers, traces). Use tabular numerals for scores and costs.
- Radius 14 px for cards, 10 px for inputs. Gold glow (`0 0 24px rgba(212,175,55,.25)`) only on active elements.
- Contrast: gold #D4AF37 on #0A0A0B is about 9:1, well above the WCAG AA minimum. Keep body text in `--text`, never gold.

## 4. Motion principles
- Motion explains the pipeline; it never decorates without purpose.
- Use durations of 150–350 ms and spring easing for panels.
- Honor `prefers-reduced-motion`: replace movement with fades, and turn off particles.
- Signature animations:
  1. **Route Rail:** the stage nodes S1→S11 light up in gold as trace events arrive, with a particle traveling along the rail.
  2. **Score Dial:** a 0–10 semicircular gauge whose needle springs to the score (e.g. 4.56). The u band is a translucent arc, tier bands are colored segments, and the sub-tier ticks are visible.
  3. **Escalation Arc:** on a verifier failure, a red pulse runs on the current tier chip, then a gold arc jumps to the next tier.
  4. **Certificate Badge:** a shield icon. Green = CERTIFIED (shows ε), amber = PROVISIONAL/LOW, red = REVOKED with a fail-safe arrow.
  5. **Cost Ticker:** live dollar and token counter per message, ticking up for each cost term.

## 5. Layout
Desktop (≥ 1200 px), three columns:
```
┌───────────┬──────────────────────────────┬──────────────────┐
│ Sessions  │          Chat                │  Route Inspector │
│ + New     │  messages, streaming         │  Score Dial      │
│ history   │  per-message certificate     │  Route Rail      │
│ settings  │  badge + cost chip           │  Tier chips      │
│           │  composer (detailed toggle,  │  Verifier result │
│           │  ε override, attach)         │  Cost breakdown  │
└───────────┴──────────────────────────────┴──────────────────┘
```
- Tablet: the inspector becomes a slide-over drawer.
- Phone (≥ 360 px, 16 px gutters): chat only; tapping a message opens the inspector as a bottom sheet. No horizontal scroll.

## 6. Screens
| Screen | Content |
|---|---|
| Onboarding | Welcome animation (the gold cascade logo drawing itself), "Add API key" (stored in the OS keyring via the backend; never shown again in full), choose a preset (API-only / Local+API), "Test connection" |
| Chat | Message list; each assistant message shows a badge (certified ε / low / revoked→failsafe), the tier used, cost, and latency. Composer with a "Detailed" toggle, an advanced ε override, and session controls |
| Route Inspector | For the selected message: Score Dial, Route Rail with per-stage timings, executor + sub-tier, verifier and result, escalations, workspace reuse, length class, and a cost breakdown by term |
| Certificates | Grid of cells (task × executor × band), colored by state; drill-down shows n, k, p-value, epoch, dependencies, and history (issued/revoked/reissued); timeline of change events |
| Ledger | Cost per 1k queries by term; tokens in/out; latency p50/p95; escalation rate; energy (MEASURED for local, ESTIMATE-labeled for API) |
| Models & Tiers | Read/edit `models.yaml` via a form: tiers, sub-tiers, local endpoint, aggregator base URL; fingerprint status per model |
| Settings | Policy (ε/δ per task, max escalations), ablation flags (advanced), MCP status and copyable connection snippet, data/log locations, theme |

## 7. Components
`ScoreDial`, `RouteRail`, `TierChip`, `CertBadge`, `CostTicker`, `VerifierCard`, `EscalationArc`, `CellGrid`, `EventTimeline`, `KeyInput` (masked), `MessageBubble`, `Composer`, `InspectorDrawer`, `StatTile`, `Sparkline`.

## 8. UI ↔ backend contract
- `POST /v1/chat/completions` (stream=true) carries normal OpenAI deltas. Extra trace events go on a separate SSE channel: `GET /cascade/v1/trace/{trace_id}/events`.
- Trace event types:
  `stage.start` `stage.end` `estimate` `route.decision` `cell.state` `exec.start` `exec.token` `exec.end` `verify.result` `escalate` `failsafe` `concise.final` `ledger.delta` `done` `error`.
- Each event is `{type, ts, query_id, stage, data}`. Example: `{"type":"estimate","data":{"score":4.56,"u":0.4,"task":"math","L":"L1"}}`.
- REST: `GET /cascade/v1/certificates`, `GET /cascade/v1/events`, `GET /cascade/v1/ledger/summary`, `GET/PUT /cascade/v1/config/models`, `POST /cascade/v1/keys` (write-only), `GET /cascade/v1/health`.

## 9. Streaming vs verification (important UX decision)
A cascade must verify before delivering, which conflicts with token streaming.
- **Default "verify-then-stream":** run and verify first, then stream the accepted answer quickly. Meanwhile the Route Rail animates, so the wait feels intentional. The latency cost is measured and reported.
- **Optional "live-draft":** stream the cheap draft greyed out; if it is accepted it turns solid, and if it is escalated it is replaced with an animation. Off by default. Never used for high-severity queries.

## 10. Accessibility and quality bar
- Keyboard navigable; visible gold focus ring; ARIA labels on the dial and badges, with text equivalents (e.g. "Score 4.56 of 10, tier T2").
- Every color-coded state also has an icon and text.
- Empty, loading, and error states are designed for every screen.
- Target performance: first load under 2 s locally; animations at 60 fps on the dev laptop (TARGET).
