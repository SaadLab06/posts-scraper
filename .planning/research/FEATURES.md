# Features Research

**Domain:** Local content analysis dashboard for Instagram Reels
**Researched:** 2026-02-24
**Overall confidence:** MEDIUM-HIGH (verified against multiple sources; specific "reel script analyzer" is a novel tool, patterns drawn from adjacent domains)

---

## Core UX Patterns

### From Transcript Analysis Tools (Otter.ai, Descript, Looppanel)

These are the interaction patterns users expect when reviewing transcribed content:

| Pattern | Description | Relevance |
|---------|-------------|-----------|
| **Clickable transcript segments** | Clicking a line in the transcript seeks to that point in media | Useful if video playback is added later; design transcript to be click-ready |
| **Active line highlighting** | Current-position indicator scrolls and highlights which sentence is being displayed | Even without playback, shows where the AI cursor is during processing |
| **Inline search** | Keyword search that jumps to matching segments in transcript | Essential when building a library of reels to compare hooks |
| **Highlight + copy** | Select any span of transcript text, copy to clipboard | Core workflow: creator spots a good hook and copies it to their notes |
| **Section labels as visual anchors** | Section headers (Hook / Middle / CTA) act as jump points, not just decorations | Users scan to the section they care about, not always reading linearly |
| **Timestamp display** | Show seconds at which each section starts | Helps creators know where in a reel each structural element lands |

### From Qualitative Research Coding Tools (MAXQDA, ATLAS.ti, Delve, Taguette)

The hook/middle/CTA breakdown is structurally equivalent to "coding" a document — applying category labels to spans of text. These tools have solved this UX well:

| Pattern | Description |
|---------|-------------|
| **Color-coded underlines or backgrounds** | Each category (hook, middle, CTA) gets a distinct color applied to its text span |
| **Left sidebar legend** | Color key shows which color maps to which label; clicking filters to that section |
| **Side panel for notes** | Annotation area next to the transcript for the user's own observations |
| **No overlapping codes** | Hook/middle/CTA are mutually exclusive — simpler than research coding, no multi-label needed |

**Confidence:** HIGH — multiple authoritative sources (Looppanel, ATLAS.ti documentation, academic research on QDA tools)

---

## Script Breakdown Presentation

This is the most important UI decision in the project. Based on research into how creators study scripts and how transcript segmentation tools present labeled content:

### Recommended: Inline Color-Coded Block View

Present the transcript as a single flowing document with each section rendered as a distinct colored block:

```
┌────────────────────────────────────────────────────────┐
│ HOOK                                        [0s – 6s]  │  ← amber/yellow background
│ "Most people waste their first 3 seconds..."           │
├────────────────────────────────────────────────────────┤
│ MIDDLE                                     [6s – 42s]  │  ← blue background
│ "Here's what actually works. First you need to..."     │
├────────────────────────────────────────────────────────┤
│ CTA                                       [42s – 52s]  │  ← green background
└────────────────────────────────────────────────────────┘
```

**Why this works:**
- Scannable at a glance — you see the three-part structure immediately
- Section boundaries are explicit, not inferred
- Color makes re-reading fast (returning users go straight to Hook section)
- Timestamp range per section helps creators understand pacing ("their hook is 6 seconds, mine is 12")

### Color Assignments (accessible palette)

| Section | Color | Hex | Rationale |
|---------|-------|-----|-----------|
| Hook | Amber | `#FEF3C7` / `#D97706` accent | Warning/attention, "this is the critical part" |
| Middle | Sky blue | `#E0F2FE` / `#0284C7` accent | Neutral, informational |
| CTA | Emerald | `#D1FAE5` / `#059669` accent | Action/go, "this is where they ask" |

Ensure section labels use both color AND text label (not color alone) — colorblind accessibility requires this.

### Per-Section Copy Button

Each section block should have a "Copy" button that copies just that section's text to clipboard. This is the primary action: a creator reads the hook, thinks "I want to reference this," and copies it.

```
HOOK  [0s–6s]  [Copy]
```

### Section Summary / AI One-Liner (nice-to-have)

Below each section label, a single AI-generated sentence summarizing what the section does:
- Hook: "Opens with a counterintuitive claim about screen time"
- Middle: "Demonstrates 3 specific habits with before/after evidence"
- CTA: "Soft sell to newsletter, uses social proof"

This surfaces the "why it works" layer without replacing the full transcript.

**Confidence:** HIGH — pattern validated against Mux interactive transcript guide, qualitative coding tool research, and Hook-Body-CTA framework documentation

---

## Dashboard Layout Patterns

### The Core Decision: Cards vs Table

Research finding: Cards are better for this use case than a table.

**Why cards win for this dashboard:**
- Each reel is a self-contained item with rich preview content (thumbnail, hook text snippet, duration)
- Visual scanning is the primary behavior — creator is looking for "which hooks were good?"
- Items are not being compared column-by-column (that is detail-view work)
- The dataset will likely be small (20–200 reels) — no need for table-density optimization

**Recommended card structure:**

```
┌──────────────────────────────────────────────────┐
│  [Thumbnail or video icon]   @username · 0:52    │
│                              Added: Feb 24 2026  │
│                                                  │
│  HOOK PREVIEW                                    │
│  "Most people waste their first 3 seconds on..." │
│                                                  │
│  [View Details]  [Copy URL]  [Delete]            │
└──────────────────────────────────────────────────┘
```

Key elements per card:
- Account/source handle (extracted from URL or user-labeled)
- Reel duration
- Date processed
- Hook text preview (first ~100 chars of the hook section) — this is the most distinctive signal
- Status badge for in-progress items (Downloading / Transcribing / Analyzing / Done / Failed)

### Dashboard States

The dashboard must handle three meaningful states:

1. **Empty state** — First visit, no reels yet. Show a clear URL input prompt, don't show an empty table.
2. **Processing state** — One or more reels being worked on. Show progress inline on the card, not a blocking modal.
3. **Library state** — Reels are ready. Show cards in processed order (newest first by default).

### Filtering and Sorting

Given this is a solo-user local tool, keep this simple:

| Control | Options | Notes |
|---------|---------|-------|
| Sort | Newest first / Oldest first | Default: newest |
| Search | Full-text search across all transcript text | Searches hook, middle, CTA content |
| Filter | None initially — add tags later if user requests | Not MVP |

Do not build complex filter panels. A single search box that searches transcript content is 80% of the value.

**Confidence:** MEDIUM-HIGH — cards vs table recommendation from uxpatterns.dev research; dashboard layout pattern from general dashboard UX research

---

## Detail View Patterns

The detail view is where the core value is delivered. A creator opens a reel's detail view to study the script.

### Recommended Layout: Single-Column with Sticky Header

```
┌─────────────────────────────────────────────────────────┐
│  ← Back    @username reel · Feb 24, 2026 · 0:52s       │  ← sticky header
│            [Copy Full Transcript]  [Open on Instagram]  │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  HOOK  [0s–6s]  [Copy]                                  │  ← amber block
│  "Most people waste their first 3 seconds on..."        │
│                                                         │
│  MIDDLE  [6s–42s]  [Copy]                               │  ← blue block
│  "Here's what actually works. You need to start..."     │
│                                                         │
│  CTA  [42s–52s]  [Copy]                                 │  ← green block
│  "Follow me for more. Link in bio."                     │
│                                                         │
│  ─────────────────────────────────────────────────────  │
│  FULL TRANSCRIPT (unformatted)         [Copy All]       │
│  "Most people waste their first 3 seconds on social..." │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**Why full transcript at the bottom:** AI section boundaries may be imperfect. Having the raw transcript visible lets the creator read without the AI's interpretation imposed on them. They can disagree with the AI's hook/CTA split.

### Notes Field

A free-text notes area per reel where the creator can write their own analysis:
```
MY NOTES:
[ What worked: strong pattern interrupt opener        ]
[ What didn't: CTA felt weak, no clear offer          ]
```

This is the qualitative layer that no AI provides. It also makes the library useful for revisiting weeks later.

### Interaction Details

- "Back" link returns to dashboard (not a full page reload — preserve scroll position)
- "Open on Instagram" opens the original URL in a new tab
- "Copy Full Transcript" copies the complete un-sectioned transcript
- Per-section "Copy" copies only that section's text
- Section timestamps shown as "[0s – 6s]" format (human-readable, not raw milliseconds)

**Confidence:** HIGH — patterns synthesized from Otter.ai help docs, Mux interactive transcript guide, and general content analysis tool research

---

## Nice-to-Have Features

Ordered by value-to-effort ratio. None of these are MVP.

### High Value, Moderate Effort

| Feature | What It Solves | How to Implement |
|---------|---------------|-----------------|
| **Hook library view** | Browse all hooks across all reels side-by-side | Filter dashboard to show only hook sections, stripped from context |
| **Search across all transcripts** | Find reels that mention a specific topic or phrase | Full-text search on transcript content in DB |
| **Processing history log** | See what failed and why | Simple log table of processed URLs with status + error message |

### Medium Value, Low Effort

| Feature | What It Solves |
|---------|---------------|
| **User-editable section boundaries** | AI gets boundaries wrong sometimes — let user drag or manually re-label |
| **Tags per reel** | Lightweight categorization: "beauty niche", "soft sell", "storytelling" |
| **Reel duration display** | Helps correlate script length with structure choices |
| **Export to markdown** | Creator wants to paste their notes into Notion/Obsidian |

### Useful But Defer Entirely

| Feature | Why Defer |
|---------|-----------|
| **Side-by-side reel comparison** | High complexity, low early use case — creator needs a library first |
| **Batch URL paste** | Nice, but single-URL flow validates faster |
| **Chart/visualization of hook lengths** | Only useful once you have 20+ reels analyzed |
| **Video playback in browser** | Complex (format compatibility, storage), not needed to study script |
| **Auto-tagging by niche** | Requires more AI inference, low priority |

**Confidence:** MEDIUM — value judgments are my own synthesis; no direct source validates this specific prioritization

---

## Processing UX (URL Submission Flow)

This deserves its own section because it is a multi-step async workflow. Research shows this is where most tools fail users (blank screens, confusing states, no recovery path).

### Recommended Flow

**Step 1 — URL input**
```
Paste Instagram Reel URL(s):
[ https://www.instagram.com/reel/... ]  [+ Add Another]

[Process Reels]
```
- Support single URL as MVP
- Show a clear CTA button
- Basic URL validation before submit (must contain instagram.com/reel/)

**Step 2 — Processing card appears immediately**

As soon as the user clicks "Process Reels," a card appears in the dashboard with a live status:
```
Processing...
[●●●○○]  Step 2 of 5: Transcribing audio
```

Do not navigate away. Do not show a spinner with no context. Show the step name.

**Multi-step status labels (exact copy):**
1. "Downloading video"
2. "Extracting audio"
3. "Transcribing (this takes 1–3 minutes)"
4. "Analyzing script structure"
5. "Done"

**Step 3 — Card updates in place to the completed state**

No page reload. The card's status badge flips to "Done" and the hook preview appears.

**Failure UX:**

```
[!] Failed: Could not download — Instagram URL may be private or invalid.
    [Retry]  [Remove]
```

Clear error message. No jargon. Retry should re-attempt the full pipeline, not just the failed step (simplicity over optimization at MVP).

**Confidence:** HIGH — pattern validated against LogRocket async UX guide; specific microcopy recommendations are from research best practices (progress indicator article)

---

## Prioritization for MVP

### Must Have (MVP Ships These)

| Feature | Why |
|---------|-----|
| URL paste input (single URL) | Core entry point |
| Multi-step processing with status labels | User has to wait 1–3 minutes; blank screen is unacceptable |
| Dashboard card list (newest first) | Shows the library |
| Hook preview on card | Lets creator scan without opening every reel |
| Detail view: color-coded sections (hook/middle/CTA) | Core value proposition |
| Per-section copy button | Primary action in study mode |
| Full transcript below sections | Safety net for AI errors |
| Processed-reel persistence across sessions | Without this the tool has no value |
| Error state with retry | Reel download fails ~20% of the time (private, deleted, geo-blocked) |

### Ship After Validation

| Feature | Trigger to Build |
|---------|-----------------|
| Notes field per reel | User reports using external notes alongside the tool |
| Full-text search | User has 10+ reels and is hunting for specific content |
| Tags | User wants to categorize by niche or style |
| Editable section boundaries | User reports AI segmentation is frequently wrong |
| Batch URL paste | User reports pasting one at a time is annoying |
| Hook library view | User has 20+ reels and wants pattern recognition |
| Export to markdown | User reports using notes in another tool |

### Explicit Anti-Features for MVP

| Feature | Why Explicitly Excluded |
|---------|------------------------|
| Video playback | Not needed to study script; adds format + storage complexity |
| Side-by-side comparison | Only useful after library is established; high implementation cost |
| Username crawling | Out of scope per PROJECT.md; triggers Instagram bot detection |
| Script writing/generation | Out of scope — this is analysis only |
| Engagement metrics (likes, views) | Not accessible without Instagram API access |
| Charts and visualizations | Premature at MVP library size |

---

## Sources

- [Interactive video transcript UX patterns — Mux](https://www.mux.com/blog/interactive-video-transcript)
- [Transcript analysis tool patterns — Looppanel](https://www.looppanel.com/blog/transcript-analysis)
- [UI patterns for async workflows and background jobs — LogRocket](https://blog.logrocket.com/ui-patterns-for-async-workflows-background-jobs-and-data-pipelines)
- [Table vs list vs cards UX patterns — uxpatterns.dev](https://uxpatterns.dev/pattern-guide/table-vs-list-vs-cards)
- [Otter.ai transcript interaction features — Otter help center](https://help.otter.ai/hc/en-us/articles/360048464113-Interact-with-your-transcript)
- [Qualitative coding UI — ATLAS.ti](https://atlasti.com/guides/qualitative-research-guide-part-2/data-coding)
- [Color coding transcripts for analysis — Insight7](https://insight7.io/how-to-color-code-interview-transcripts-for-analysis/)
- [Hook-Body-CTA framework for UGC scripts — WinAds](https://winads.app/blog/ugc-script-structure-the-hook-body-cta-framework-that-prints-money/)
- [Two-panel selector UX pattern — Interaction Design Foundation](https://www.interaction-design.org/literature/article/two-panel-selectors-for-easy-access-of-content)
- [Progress indicator UI for multi-step processing — Cieden](https://cieden.com/book/atoms/progress-indicator/progress-indicator-ui)
- [Dashboard UX design principles 2025 — Pencil & Paper](https://www.pencilandpaper.io/articles/ux-pattern-analysis-data-dashboards)
