# ACE-Step Desktop Music Generator

Local Tkinter desktop app for ACE-Step 3.5B. It randomly picks one poem from
`poem/` as the prompt, generates music, randomly picks 127 images from `image/`,
and exports a 381-second MP4 video, with each image shown for 3 seconds.

The intermediate music is saved as MP3, and the final output is MP4.

## Run

```powershell
cd C:\Users\heubme2024\Desktop\music
python app.py
```

You can also double-click `run.bat`.

## Buttons

- `Generate`: randomly chooses a poem prompt, creates a 381-second MP3 in `data/outputs/`, picks 127 random images, and creates a 381-second MP4 in `data/videos/`.
- `OK`: marks the current MP3 as a positive training example and copies it to `data/positives/`.
- `NO`: marks the current MP3 as a negative example and copies it to `data/negatives/`.
- `Download`: saves the current MP4 wherever you choose and keeps a copy in `data/favorites/`.
- `Update`: trains a LoRA immediately using all unused OK examples.

Put your own slideshow images here:

```text
image/
```

Supported formats: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`.
You can also choose a different image folder directly in the app.

## Model Weights

Weights are loaded from:

```text
models/ACE-Step-v1-3.5B
```

If the weights need to be downloaded again:

```powershell
.\download_model.ps1
```

## Project Layout

```text
app.py                    Tkinter desktop UI
config.yaml               Paths and training/generation knobs
lora_config.json          LoRA rank and target modules
download_model.ps1        Downloads ACE-Step weights
setup_ace_step.ps1        Clones and installs ACE-Step
src/generator.py          ACE-Step pipeline wrapper, outputs MP3
src/video.py              Random background selection and MP4 export
src/preferences.py        SQLite ratings database
src/trainer_worker.py     Background/manual LoRA trainer
data/outputs/             Generated MP3 files
data/videos/              Generated MP4 files
image/                    Image pool for 127-frame slideshow
poem/                     Poem prompt pool
data/positives/           OK-rated copies
data/negatives/           NO-rated copies
data/favorites/           Download copies
datasets/                 Per-run training datasets
checkpoints/lora/         Trained LoRA adapters
vendor/ACE-Step/          ACE-Step source checkout
```
