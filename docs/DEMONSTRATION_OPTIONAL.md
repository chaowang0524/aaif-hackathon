# Optional demonstration

Live application URL: http://135.181.63.172:8501 (temporary: runs on a rented instance during the hackathon
and judging, then shut down)

Reviewer access: open the link, no login. Keep *Photo source = Sample garment*, pick a garment, then
**Register item** → check the AI-filled record → choose *Reuse*, a condition and any defects → **Confirm** →
approve or change the price → download the label. "Recent items" and "Price history" at the bottom show
the records and the override rate. The **Inventory** page (sidebar) lists all items with stock figures; type an item ID to see its record and label, and *Mark as sold* to record a sale.

What it demonstrates: stages 1–6 of the workflow in the README (photo → AI product record → employee sorting →
price suggestion → employee approval → barcode label), with real AI calls (Kimi vision model via GAIK `VisionExtractor`).

Known limitations: synthetic price table; shared demo database (other visitors' items appear in the lists);
no printer or till integration (sales are entered by hand); voice input not connected. Please don't upload photos of people.
