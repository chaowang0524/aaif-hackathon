# Sample inputs

`garments/<garment_id>/{front,back,brand}.jpg`: 24 donated garments photographed at a sorting
station (a fixed overhead camera). Some brand photos were removed upstream for privacy, so not every
garment has `brand.jpg`. The photos were resized to 1024 px and their metadata stripped by `solution/intake.py: prepare_photo`.

`ground_truth.csv`: the human labels for those garments (type, brand, condition 1–5, `usage` =
Reuse/Export/Recycle/Repair, price band, damage). **Used only to evaluate the AI's output; never shown to the model.**

Regenerate with `.venv/bin/python solution/prepare_samples.py` (seeded and stratified by `usage`, 6 per outcome).

## Source and licence
Gold `eval` split of [chibifire/zenodo-second-hand-fashion-v3](https://huggingface.co/datasets/chibifire/zenodo-second-hand-fashion-v3),
repacked from the Zenodo Second-Hand Fashion dataset, DOI [10.5281/zenodo.13788681](https://doi.org/10.5281/zenodo.13788681),
by Nauman et al. (RISE, Wargön Innovation, Myrorna). Licence: CC-BY-4.0.
