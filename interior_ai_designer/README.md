# Interior AI Concept Studio — Server-Key Edition

A Streamlit app for collecting an interior-design brief and generating a mood board plus an interior concept from uploaded room photos or a verified floor plan.

## What changed

Customers no longer enter an OpenAI API key. The app reads one private key from the server using either:

- the `OPENAI_API_KEY` environment variable, or
- Streamlit's server-side secrets file.

Never paste a real API key into `app.py`, commit it to Git, or distribute it inside the ZIP.

## Local setup on Windows

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
mkdir .streamlit
copy .streamlit\secrets.toml.example .streamlit\secrets.toml
notepad .streamlit\secrets.toml
python -m streamlit run app.py
```

Replace the placeholder inside `.streamlit/secrets.toml` with your real key:

```toml
OPENAI_API_KEY = "sk-proj-your-private-key"
```

The real `.streamlit/secrets.toml` is ignored by Git.

## Hosted deployment

Set `OPENAI_API_KEY` in your hosting platform's secret or environment-variable dashboard. Do not upload the real secrets file to a public repository.

For a commercial launch, place authentication, subscriptions or credits, per-user generation limits, abuse protection, and usage logging in front of generation. A hidden API key alone does not stop an anonymous user from repeatedly spending your API balance.

## Layout-verification workflow

1. Upload the original floor plan.
2. Optionally upload a marked-up or corrected floor plan.
3. Enter room relationships, dimensions, door/window positions, fixed elements, and corrections.
4. Complete the verification checklist.
5. Generate the concept package.

## Important limitation

This improves consistency but does not create a measured BIM or CAD model. Always verify dimensions and layout before client approval or construction.


## Rendering uploaded room photos

1. Select **Uploaded room photos** under **Render from**.
2. Upload one to four JPG, PNG, or WebP images.
3. The first image controls the main camera viewpoint; extra images provide context.
4. Choose the design theme and add any fixed-element or non-negotiable notes.
5. Generate the concept package.

The photo workflow asks the image model to preserve the room envelope, camera perspective, doors, windows, structural elements, and fixed services while changing finishes, furniture, lighting, joinery, textiles, and decor.
