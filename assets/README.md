[![](mark.svg) Takdiff](../README.md) / [Contributing](../CONTRIBUTING.md) · **Artwork** · [Changelog](../CHANGELOG.md) · [Security](../SECURITY.md)

# Takdiff artwork and writing guide

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="banners/comic.gif">
  <img alt="Takdiff between the drafting desk and the archive" src="banners/comic.jpg">
</picture>

**Record the decision. Cite it in the next change.**

The drafter decides what belongs on the card. The mechanical arm finds it again. Keep that division of work clear in the illustrations and the copy. People approve decisions. Agents draft them, retrieve them, and cite the revision they read.

## Banners

The [README](../README.md) uses the comic strip in light mode and the retrieval scene in dark mode. The [setup guide](../docs/setup.md) opens with the blueprint. The [search guide](../docs/search.md) uses retrieval.

Pair each GIF with its matching JPEG. Show the animation only when the reader has no preference for reduced motion. Keep the page title and instructions in Markdown so they work without images.

| Banner | Size | Animation | Still |
| --- | --- | --- | --- |
| Comic strip | 1440 × 320 | [Pencil stroke](banners/comic.gif) | [JPEG](banners/comic.jpg) |
| Retrieval | 1440 × 360 | [Mechanical arm](banners/retrieve.gif) | [JPEG](banners/retrieve.jpg) |
| Blueprint | 1280 × 360 | [Drafting crosshair](banners/blueprint.gif) | [JPEG](banners/blueprint.jpg) |

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="banners/retrieve.gif">
  <img alt="A mechanical arm lifts a floor plan out of the archive." src="banners/retrieve.jpg">
</picture>

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="banners/blueprint.gif">
  <img alt="A crosshair fills the Takdiff lettering on a blue drafting grid." src="banners/blueprint.jpg">
</picture>

## Avatars

Use the desk for [host setup](../docs/hosts.md) and [contributing](../CONTRIBUTING.md), the drawer for the [reference](../docs/reference.md), and the animated card for the [MCP server](../docs/mcp.md).

The full scenes keep the entire original illustration between two halftone strips. The close crops fill the square. All four are 768 × 768.

| [Drafting desk](avatars/drafting.jpg) | [Desk close-up](avatars/drafting-close.jpg) | [Archive](avatars/archive.jpg) | [Archive close-up](avatars/archive-close.jpg) |
| --- | --- | --- | --- |
| ![Full desk](avatars/drafting.jpg) | ![Pencil and plan](avatars/drafting-close.jpg) | ![Full drawer](avatars/archive.jpg) | ![Arm and card](avatars/archive-close.jpg) |

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="avatars/file.gif">
  <img width="128" alt="A mechanical arm filing a blueprint" src="avatars/file.jpg">
</picture>

[Animated avatar](avatars/file.gif) · [Still avatar](avatars/file.jpg) · 256 × 256

## Social preview

[![Takdiff above the two original scenes](cover.jpg)](cover.jpg)

[Social cover](cover.jpg) · 1280 × 640 · [Wide masthead](takdiff.jpg) · [Vector wordmark](wordmark.svg)

## Guide illustrations

| [Record a decision](drafting.jpg) | [Find a decision](archive.jpg) |
| --- | --- |
| ![A drafter checks a plan.](drafting.jpg) | ![A mechanical arm selects a card.](archive.jpg) |
| Use the desk for planning, review, and approval. | Use the drawer for search, retrieval, and citations. |

In [Day-to-day use](../docs/usage.md), the two illustrations link to the corresponding prompts.

Use the ![Takdiff](mark.svg) [index card mark](mark.svg) for compact navigation. Place the black wordmark on yellow or cream.

## Print palette

| Ink | Hex | Use |
| --- | --- | --- |
| Yellow | `#FFDA00` | Background and starting points |
| Black | `#100E09` | Lettering, outlines, and shadows |
| Paper | `#FFEFC4` | Cards and intermediate steps |
| Blueprint blue | `#173788` | Technical detail and results with white lettering |

For new illustrations, frame one action close up. Use heavy black contours, halftone shadows, and a yellow field. Draw the plan in blue on cream stock. Keep instructions and labels in Markdown so readers can search and copy them.

## Writing

Use **Takdiff** in prose and `takdiff` in install commands and terminal examples. Lead with the question the developer is trying to answer. Give the constraint, explain why it exists, and link to the decision at the revision that supports the answer.

> **Should we retry failed notifications?**
>
> No. A retry can arrive after a newer notification and show stale status. Log the dropped delivery with its identifier.

[Should we add a retry?](../README.md#should-we-add-a-retry) shows the full citation.
