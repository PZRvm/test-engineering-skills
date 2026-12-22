# Evidence Image Rules

Use `scripts/evidence_images.py` for all image work; run its `--help` for arguments and the batch spec format, and never write ad-hoc image scripts.

## 1. Which Images Each Issue Gets

Add images for every material the internal card `Location` cites, in that order, and show both sides of a `Conflict`.

| Image | When to add it | How to draw it |
|---|---|---|
| Annotated PRD source | The issue cites a sentence from the requirement text | Capture the surrounding paragraph and fit the red box tightly around the cited sentence, one box across line breaks |
| Annotated PRD design | The issue cites a design draft embedded in the document, or the cited text exists only inside a design draft | Crop the target area from the original and box the matching element in red |
| Prototype | The issue cites a prototype page, dialog, or state | Use a real screenshot, with a red box when a specific element must be pointed out |

- Box only what this issue cites; when one image has several boxes, number them ①② and explain each one in the footnotes or the internal caption.
- In internal issue cards, the `> Caption:` blockquote transcribes the text inside the red boxes verbatim and states how it relates to the issue.
- When the cited text cannot be found in the screenshots, keep the issue list text as it is and record the difference in the delivery notes.
- When no image can be provided at all (plain text only, prototype cannot be exported, etc.), write `**No image reason**: <reason>` in the card or item.

## 2. Storage and References

- Keep annotated images in `<output_dir>/source/annotated/` with the issue ID in the file name, such as `text-R1-required-fields.png` and `design-01-toolbar.png`.
- **Internal issue cards**: insert images after `Source and Prototype State` and before `Issue`, followed on the next line by a `> Caption:` blockquote.
- **Product decision list**: reuse linked internal `R` cards' annotated images directly after `Decision needed` as bare relative links from `<output_dir>` (`![](source/annotated/...)`), **without** `**Rxx evidence**` headings and **without** `> Caption:` blockquotes; never regenerate or duplicate the same image.

## 3. How to Locate and Box

1. For long or virtually scrolling material, capture screen by screen with about one screen of overlap, then build a thumbnail index with `sheet` to locate the target screens.
2. Inspect the target area with `grid` (add `--scale 2` for small text) and read crop and box coordinates off the labeled gridlines.
3. Generate images with `annotate` (batch multiple items in one spec), cutting crops between lines so no half line remains.
4. Review every output with the image viewer: the red box must tightly frame the cited content and text must be legible; otherwise adjust coordinates and regenerate.
