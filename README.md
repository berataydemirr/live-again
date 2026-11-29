# Live Again

> **Demo access:** open https://live-again.netlify.app/#k=Mbyvl6nl81w721OvM2D8XDR0ncl_TgTy
> or enter the access key `Mbyvl6nl81w721OvM2D8XDR0ncl_TgTy` when the site asks for it.

Many family memories were never photographed. For people living with dementia this is a hard reality: as memories fade, families are left with stories told in pieces and nothing to look at together.

Live Again turns those fragmented stories into dreamlike images, short clips and a narrated film. You type, speak or upload an old photo, and the app builds a scene you can correct in plain words until it feels right. Each correction adds a detail and the scene becomes a gentle cue for remembering. The idea comes from reminiscence work, where a single photo, sound or place can bring a forgotten moment back.

Live Again is built with dementia in mind, but it is open to anyone who wants to preserve a memory or relive a cherished moment. It is a family companion, **not a medical product**, and makes no diagnosis or treatment claims.

- **Live site:** https://live-again.netlify.app
- **API docs:** https://live-again-main.fastapicloud.dev/docs

## How it works

1. **Tell:** type, speak or upload a photo or video. Speech is transcribed straight into the text box.
2. **See:** the app extracts the era, place and moments, fills gaps from period archives and draws a soft, dreamlike image. Say *"it was evening, not morning"* and it redraws.
3. **Watch:** the chosen image becomes a 6 second clip, then a short film with period sounds, narration and music.

A voice mode lets an older relative build the scene just by talking.

## Privacy

- Names, ID numbers, phones, addresses and IBANs are masked before anything leaves the server.
- Photo metadata is removed and faces are blurred unless the family allows otherwise. Raw video never leaves.
- Every outside call is logged and visible in the app. Records are backed up encrypted.
- The site is protected by a shared family access key, with rate limits and a daily spending cap.

Details: [`docs/kvkk.md`](docs/kvkk.md).

## Models on fal

We picked each model for quality at a fair price.

| Role | Model | Why |
|---|---|---|
| Story and scene | Gemini 2.5 Flash | Fast, good Turkish, about 1 cent per call |
| Images and edits | Nano Banana 2.1 | Consistent edits, 4 cents per image |
| Animation | MiniMax H3 Max Turbo | Slow dreamy motion at half the price of H3 Max |
| Narration | MiniMax Speech 2.8 Turbo | Warm Turkish voice, cheaper than HD |
| Music | MiniMax Music 2.6 | 15 cents per track |
| Ambient sound | ElevenLabs SFX, MMAudio | Looping period soundscapes |

A full narrated film costs under two dollars. More in [`docs/fal-models.md`](docs/fal-models.md).

## Run locally

Needs Node 22+, [`uv`](https://docs.astral.sh/uv/) and a fal.ai key. On Windows, clone to a short path such as `C:\code\live-again`.

```powershell
npm ci
uv sync --project apps/api
Copy-Item apps/api/.env.example apps/api/.env      # add FAL_KEY
Copy-Item apps/web/.env.example apps/web/.env.local
npm run dev
```

Web runs on `http://localhost:3000`, API on `http://localhost:8000`.

## Stack and deploy

- **Web (`apps/web`):** Next.js 16, Tailwind 4, shadcn. Netlify builds `main` on commits containing `[deploy]`.
- **API (`apps/api`):** FastAPI, Python 3.11+. FastAPI Cloud deploys every push to `main`.
- **Docs:** [`docs/architecture.md`](docs/architecture.md), [`docs/fal-models.md`](docs/fal-models.md), [`docs/kvkk.md`](docs/kvkk.md).

Every generated image and film is a **synthetic memory**, not a real record, and is always labelled as such.
