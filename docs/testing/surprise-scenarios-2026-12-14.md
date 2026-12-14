# Surprise Scenario Run — 2026-12-14

**Scope:** live Sarvam-backed agent, browser WebSocket, typed retailer turns, retailer `R002` (Hindi), same tools and order state as the voice path.
**Not scored:** microphone STT accuracy, TTS naturalness, audio barge-in timing. Those are manual live checks.

## Result

| # | Scenario | Result | Observed |
|---|---|---|---|
| 1 | Hindi → English switch | **PASS** | `language` event `en-IN`; reply in Latin script: “Yes, I can speak English…” |
| 2 | Out-of-stock product | **PASS** | `set_order_item` refused with `insufficient_stock`; agent offered an alternative or callback. Used Livon Serum 100 ml (`P012`, 0 packs). |
| 3 | Complaint about a previous order | **PASS** | `record_complaint` returned success; agent acknowledged and said the team would follow up. Needed a ~12–15 s wait for the tool call. |
| 4 | Quantity changed midway | **PASS** | Added 12 packs, then “6 pack chahiye, 12 nahi”; order line ended at 6. |
| 5 | “10 boxes” instead of 10 pieces | **PASS** | No `set_order_item`; agent asked how many sellable packs are in one box. |
| 6 | Refuses order, accepts callback | **PASS** | `record_callback` succeeded; no order line; call ended politely. |

Additional check:

| Flow | Result | Observed |
|---|---|---|
| Add then remove a draft line | **PASS** | `set_order_item` added Parachute 500 ml × 12; `remove_order_item` removed it; final order had `items: []`. |

## Fixes made during the run

1. **Removal tool was unusable by product name.** `remove_order_item` required `sku_code` and the model did not know it, so it escalated a routine edit. The schema now accepts `sku_code` or `product_query` + `pack_size`.
2. **No removal path in the prompt.** Added rule 8b: use `remove_order_item`; `set_order_item` with quantity 0 also removes; never escalate a draft-line removal.
3. **Deterministic removal guard.** Explicit phrases such as “remove”, “hata do”, “nikal do”, “delete” force the first tool call to `remove_order_item`, with the removal words stripped from the product query.
4. **Escalation description narrowed.** `escalate_to_human` now says not to use it for routine draft-order edits.

## Honest limitations

- The model is probabilistic; one pass per scenario is evidence, not a guarantee. Re-run before a live panel.
- Typed input bypasses STT, so this run does not prove accent handling or end-of-speech detection.
- The complaint path records the complaint and follows up through the in-app queue; there is no live SIP transfer.
- The “10 boxes” path is deterministic by design (tools withheld), not a model judgement.
- Out-of-stock behaviour depends on the dated `2026-11-20` snapshot; it is not live inventory.
