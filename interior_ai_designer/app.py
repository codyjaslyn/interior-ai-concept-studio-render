import base64
import io
import os
from dataclasses import dataclass
from typing import Optional

import streamlit as st
from PIL import Image, ImageDraw, ImageFont

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


THEMES = {
    "Modern Minimalist": "clean lines, warm neutrals, natural oak, soft indirect lighting, uncluttered styling",
    "Japandi": "Japanese and Scandinavian fusion, pale timber, limewash, tactile linen, calm earthy palette",
    "Contemporary Luxury": "refined stone, brushed metal, layered lighting, tailored furniture, sophisticated neutrals",
    "Scandinavian": "bright airy spaces, light wood, practical furniture, soft textiles, simple forms",
    "Industrial": "exposed concrete, black metal, warm timber, practical lighting, loft-inspired details",
    "Mid-Century Modern": "walnut furniture, sculptural lighting, tapered legs, muted greens and warm accents",
    "Coastal": "light natural textures, pale blue and sand palette, breezy linen, relaxed furniture",
    "Modern Farmhouse": "warm whites, timber details, shaker profiles, comfortable furniture, subtle rustic texture",
    "Art Deco": "geometric forms, rich jewel accents, brass details, velvet, elegant statement lighting",
    "Eclectic": "curated mix of eras, expressive art, layered patterns, balanced bold colour and texture",
}

HOUSE_TYPES = [
    "HDB 2-Room", "HDB 3-Room", "HDB 4-Room", "HDB 5-Room", "Executive Apartment",
    "Condominium", "Studio Apartment", "Loft", "Terrace House", "Semi-Detached House",
    "Detached House / Bungalow", "Other"
]

ROOM_OPTIONS = [
    "Whole Home", "Living Room", "Dining Room", "Kitchen", "Master Bedroom",
    "Bedroom", "Study", "Bathroom", "Entryway"
]


@dataclass
class ProjectInput:
    client_name: str
    theme: str
    house_type: str
    room_scope: str
    ceiling_height: str
    camera_direction: str
    room_labels: str
    key_dimensions: str
    door_window_notes: str
    opening_inventory: str
    fixed_elements: str
    layout_corrections: str
    notes: str
    floorplan: Optional[Image.Image]
    reference_plan: Optional[Image.Image]
    room_photos: list[Image.Image]
    render_source: str


def uploaded_file_to_image(uploaded_file) -> Image.Image:
    data = uploaded_file.getvalue()
    suffix = uploaded_file.name.lower().split(".")[-1]
    if suffix == "pdf":
        if fitz is None:
            raise RuntimeError("PDF support requires PyMuPDF. Run: pip install pymupdf")
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.page_count < 1:
            raise ValueError("The uploaded PDF has no pages.")
        page = doc.load_page(0)
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    return Image.open(io.BytesIO(data)).convert("RGB")



def make_photo_contact_sheet(images: list[Image.Image]) -> Image.Image:
    """Combine uploaded room photos into one labelled reference image for editing."""
    if not images:
        raise ValueError("At least one room photo is required.")

    prepared = []
    for image in images[:4]:
        item = image.copy().convert("RGB")
        item.thumbnail((768, 576))
        prepared.append(item)

    columns = 1 if len(prepared) == 1 else 2
    rows = (len(prepared) + columns - 1) // columns
    cell_w, cell_h = 800, 630
    sheet = Image.new("RGB", (columns * cell_w, rows * cell_h), "white")
    draw = ImageDraw.Draw(sheet)

    for index, image in enumerate(prepared):
        col, row = index % columns, index // columns
        x0, y0 = col * cell_w, row * cell_h
        x = x0 + (cell_w - image.width) // 2
        y = y0 + 42 + (576 - image.height) // 2
        sheet.paste(image, (x, y))
        draw.text((x0 + 20, y0 + 12), f"Room photo {index + 1}", fill="black")
        draw.rectangle((x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + cell_h - 8), outline="#999999", width=2)

    return sheet

def demo_image(title: str, subtitle: str, floorplan: Optional[Image.Image] = None) -> Image.Image:
    canvas = Image.new("RGB", (1536, 1024), "#eee9e1")
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((45, 45, 1491, 979), radius=28, fill="#faf8f4", outline="#c9c0b4", width=3)
    draw.text((90, 85), title, fill="#27231f")
    draw.text((90, 130), subtitle[:140], fill="#665f57")

    swatches = ["#d9c9b7", "#a9957f", "#806b58", "#ede7dc", "#4d5148"]
    for i, colour in enumerate(swatches):
        x = 90 + i * 150
        draw.rounded_rectangle((x, 205, x + 120, 325), radius=16, fill=colour)

    labels = ["Palette", "Materials", "Furniture", "Lighting"]
    for i, label in enumerate(labels):
        x = 90 + (i % 2) * 420
        y = 390 + (i // 2) * 230
        draw.rounded_rectangle((x, y, x + 360, y + 175), radius=18, fill="#e3ddd3")
        draw.text((x + 22, y + 22), label, fill="#302c28")

    if floorplan is not None:
        fp = floorplan.copy()
        fp.thumbnail((500, 620))
        x = 930 + (500 - fp.width) // 2
        y = 230 + (620 - fp.height) // 2
        canvas.paste(fp, (x, y))
        draw.rounded_rectangle((900, 200, 1460, 880), radius=20, outline="#9d9388", width=3)
        draw.text((930, 900), "Floor-plan reference", fill="#665f57")
    return canvas


def get_server_api_key() -> str:
    """Load the private API key from server-side secrets only."""
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if key:
        return key

    try:
        return str(st.secrets.get("OPENAI_API_KEY", "")).strip()
    except Exception:
        return ""


def generate_image(prompt: str, reference: Optional[Image.Image] = None) -> Image.Image:
    api_key = get_server_api_key()
    if OpenAI is None:
        raise RuntimeError("The OpenAI package is not installed. Run: pip install -r requirements.txt")
    if not api_key:
        raise RuntimeError(
            "The server is missing OPENAI_API_KEY. Add it to your hosting provider's secret settings "
            "or to .streamlit/secrets.toml for local development."
        )

    client = OpenAI(api_key=api_key)
    if reference is None:
        result = client.images.generate(
            model="gpt-image-2",
            prompt=prompt,
            size="1536x1024",
            quality="medium",
            output_format="png",
        )
    else:
        buffer = io.BytesIO()
        reference.save(buffer, format="PNG")
        buffer.seek(0)
        buffer.name = "floorplan.png"
        result = client.images.edit(
            model="gpt-image-2",
            image=buffer,
            prompt=prompt,
            size="1536x1024",
            quality="medium",
            output_format="png",
        )

    encoded = result.data[0].b64_json
    return Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")


def image_download_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def build_prompts(project: ProjectInput) -> tuple[str, str]:
    theme_details = THEMES[project.theme]
    notes = project.notes.strip() or "No additional client notes."

    mood_prompt = f"""
Create a professional interior-design mood board for a {project.house_type}, focused on {project.room_scope}.
Design direction: {project.theme} — {theme_details}.
Include a coordinated colour palette, material samples, flooring, wall finish, fabric, key furniture silhouettes,
lighting references and two tasteful decor accents. Editorial presentation, premium interior design studio style,
clean grid, realistic material textures, no people, no logos, no readable brand names.
Client notes: {notes}
""".strip()

    if project.render_source == "Uploaded room photos":
        render_prompt = f"""
Transform the uploaded room photo reference into a photorealistic redesigned interior for a {project.house_type},
focused on {project.room_scope}, in a {project.theme} style: {theme_details}.

PHOTO PRESERVATION RULES — KEEP THE EXISTING SPACE RECOGNISABLE:
- Preserve the camera viewpoint, room envelope, ceiling height, wall positions, windows, doors and visible openings.
- Preserve structural columns, beams, built-ins and fixed service locations unless the designer explicitly requests a change.
- Do not invent extra rooms, doors, windows, corridors or architectural openings.
- Keep the same perspective and approximate lens characteristics as the primary uploaded photo.
- Use additional uploaded photos only to understand the same room or connected area; do not create a collage in the result.
- Remove movable furniture only as needed for the redesign, while keeping the architecture faithful.
- Apply the selected theme through finishes, furniture, lighting, joinery, textiles and decor.
- Produce one seamless, realistic finished-room visualization, not a mood board, split screen or before-and-after image.

DESIGNER NOTES:
- Ceiling height: {project.ceiling_height}
- Camera/view instruction: {project.camera_direction}
- Fixed elements and service zones: {project.fixed_elements}
- Corrections or non-negotiable instructions: {project.layout_corrections}
- Client notes: {notes}

No people, text, logos or watermarks. Use realistic scale, practical clearances and buildable materials.
""".strip()
        return mood_prompt, render_prompt

    render_prompt = f"""
Use the uploaded verified floor-plan reference as a strict architectural constraint for a photorealistic 3D interior
concept rendering of a {project.house_type}, focused on {project.room_scope}, in a {project.theme} style: {theme_details}.

VERIFIED LAYOUT INFORMATION SUPPLIED BY THE DESIGNER:
- Room labels and relationships: {project.room_labels}
- Key dimensions and clearances: {project.key_dimensions}
- Doors and windows: {project.door_window_notes}
- Exact opening inventory: {project.opening_inventory}
- Fixed elements and service zones: {project.fixed_elements}
- Corrections or special layout instructions: {project.layout_corrections}

LAYOUT RULES — DO NOT CHANGE OR INVENT:
- Treat the verified floor plan and the written layout information above as higher priority than visual styling.
- Keep every room in the same position and preserve all room relationships and circulation paths.
- Preserve wall locations, wall lengths and proportions according to the stated dimensions.
- Preserve all stated door positions, opening widths, swing directions, window locations and window proportions.
- The exact opening inventory is a hard constraint. The final image must contain no door, doorway, arch, passage, window, sliding panel, or wall opening unless it is explicitly listed or clearly drawn on the verified plan.
- A closed wall on the verified plan must remain a continuous closed wall in the render. Never turn a blank wall into a doorway, corridor, niche, arch, or opening.
- Do not duplicate an opening merely to improve composition or visibility.
- Preserve kitchens, bathrooms, columns, structural walls, service shafts and other fixed elements.
- Do not add, remove, merge, split or relocate rooms.
- Do not move walls, close existing openings, create new openings or substitute a generic layout.
- Where the drawing is unclear, follow the designer's written verification notes instead of guessing.
- When neither the drawing nor notes prove that an opening exists, render a solid wall. Uncertainty means CLOSED WALL, not an invented door.
- Before producing the image, internally verify every visible opening against the exact opening inventory and remove any unmatched opening.
- If an area cannot be shown accurately from the requested camera, omit it from view rather than redesigning it.

PROJECT CONTROLS:
- Ceiling height: {project.ceiling_height}
- Requested camera/view direction: {project.camera_direction}
- Apply the selected theme only through furniture, finishes, colours, lighting, joinery and decor.
- Use realistic scale, practical furniture clearances and buildable materials.
- Do not add people, plan labels, dimensions, logos or watermarks to the final render.
- Accuracy priority order: (1) annotated/corrected plan, (2) exact opening inventory, (3) written corrections, (4) original plan, (5) styling.
- The composition must adapt to the architecture; the architecture must never adapt to the composition.

FINAL OPENING CHECK:
Every visible door/window/opening must match one listed opening. Any unlisted opening is an error and must be replaced by a continuous wall matching the surrounding finish.

Client notes: {notes}
Important: produce one design-concept visualization only. This is not a measured BIM model or construction drawing.
All geometry and dimensions must still be checked by the designer before client approval or construction.
""".strip()
    return mood_prompt, render_prompt


st.set_page_config(page_title="Interior AI Concept Studio", page_icon="🏠", layout="wide")

# Keep generated results available across Streamlit reruns, including download clicks.
for key, default in {
    "mood_board_bytes": None,
    "render_bytes": None,
    "generated_project_name": "",
    "saved_mood_prompt": "",
    "saved_render_prompt": "",
    "generated_render_source": "",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

st.title("Interior AI Concept Studio")
st.caption("Collect a client brief, upload room photos or a floor plan, and generate a mood board plus interior concept rendering.")

with st.sidebar:
    st.header("Client brief")
    client_name = st.text_input("Client / project name", placeholder="e.g. Tan Residence")
    theme = st.selectbox("Preferred theme", list(THEMES.keys()))
    house_type = st.selectbox("House type", HOUSE_TYPES)
    room_scope = st.selectbox("Renovation scope", ROOM_OPTIONS)
    ceiling_height = st.selectbox(
        "Ceiling height",
        ["Not specified", "2.4 m", "2.6 m", "2.8 m", "3.0 m", "Above 3.0 m"],
        help="Select the nearest known height. Exact dimensions should still be verified manually.",
    )
    camera_direction = st.text_input(
        "Camera location and viewing direction",
        placeholder="e.g. From living-room entrance looking toward the balcony",
        help="Describe where the virtual camera should stand and what it should face.",
    )
    notes = st.text_area("Needs, colours, budget notes or special requests", height=110)
    render_source = st.radio(
        "Render from",
        ["Uploaded room photos", "Floor plan"],
        help="Choose room photos to redesign an existing space, or a floor plan to create a new concept view.",
    )
    photo_uploads = st.file_uploader(
        "Upload room photo(s)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        disabled=render_source != "Uploaded room photos",
        help="Upload up to 4 clear photos. The first photo controls the main camera view.",
    )
    uploaded = st.file_uploader(
        "Upload original floor-plan layout",
        type=["png", "jpg", "jpeg", "webp", "pdf"],
        disabled=render_source != "Floor plan",
    )
    annotated_uploaded = st.file_uploader(
        "Optional: upload annotated / corrected floor plan",
        type=["png", "jpg", "jpeg", "webp", "pdf"],
        help="Use a marked-up plan showing corrected walls, room names, doors, windows, dimensions and camera direction.",
    )

    st.divider()
    st.header("Layout verification")
    st.caption("Complete this before rendering. Written corrections take priority when the drawing is unclear.")
    room_labels = st.text_area(
        "Room labels and relationships",
        placeholder="Living room beside dining; kitchen behind dining; bedroom 2 opens from corridor...",
        height=90,
    )
    key_dimensions = st.text_area(
        "Key dimensions and clearances",
        placeholder="Living 4.2m x 3.6m; corridor 1.0m wide; sofa-to-TV 2.8m...",
        height=90,
    )
    door_window_notes = st.text_area(
        "Door and window positions",
        placeholder="D1 main door on south wall, swings inward; W1 balcony glazing on east wall...",
        height=90,
    )
    opening_inventory = st.text_area(
        "Exact opening inventory (required for strict mode)",
        placeholder="Example: 3 doors total: D1 main entrance, D2 bedroom, D3 bathroom. 2 windows total: W1 living, W2 bedroom. No other openings.",
        height=100,
        help="List the exact number and location of every door, doorway, arch, window and sliding opening. Anything not listed will be treated as a solid wall.",
    )
    fixed_elements = st.text_area(
        "Fixed elements / service zones",
        placeholder="Structural column beside kitchen; plumbing stack in bathroom; DB box near entry...",
        height=90,
    )
    layout_corrections = st.text_area(
        "Corrections and non-negotiable instructions",
        placeholder="Do not remove study wall; keep kitchen entrance; no new openings...",
        height=90,
    )
    verify_boxes = [
        st.checkbox("I checked the room names and room relationships."),
        st.checkbox("I checked the main wall, door and window positions and listed every opening."),
        st.checkbox("I entered important dimensions or noted when they are unavailable."),
        st.checkbox("I understand the result remains a concept visualization."),
    ]
    layout_confirmed = all(verify_boxes)
    generate = st.button(
        "Generate verified concept package",
        type="primary",
        use_container_width=True,
        disabled=(render_source == "Floor plan" and not layout_confirmed),
        help=(
            "Complete all layout-verification checkboxes first."
            if render_source == "Floor plan"
            else "Upload at least one room photo, then generate the redesign."
        ),
    )

if render_source == "Floor plan":
    st.info("Complete the Layout Verification section before generating. An annotated plan is strongly recommended when the original drawing is unclear.")
else:
    st.info("Upload one to four room photos. The first photo determines the main rendered viewpoint.")

room_photos = []
if photo_uploads:
    for photo_upload in photo_uploads[:4]:
        try:
            room_photos.append(uploaded_file_to_image(photo_upload))
        except Exception as exc:
            st.error(f"Could not read {photo_upload.name}: {exc}")
    if room_photos:
        st.subheader("Uploaded room photos")
        photo_columns = st.columns(min(len(room_photos), 4))
        for index, photo in enumerate(room_photos):
            with photo_columns[index]:
                st.image(photo, caption=f"Photo {index + 1}" + (" — primary view" if index == 0 else ""), use_container_width=True)

if uploaded:
    try:
        floorplan = uploaded_file_to_image(uploaded)
        st.subheader("Original floor plan")
        st.image(floorplan, use_container_width=True)
    except Exception as exc:
        st.error(f"Could not read the original floor plan: {exc}")
        floorplan = None
else:
    floorplan = None

annotated_plan = None
if annotated_uploaded:
    try:
        annotated_plan = uploaded_file_to_image(annotated_uploaded)
        st.subheader("Annotated / corrected reference")
        st.image(annotated_plan, use_container_width=True)
        st.success("The annotated plan will be used as the primary render reference.")
    except Exception as exc:
        st.error(f"Could not read the annotated floor plan: {exc}")

if generate:
    if render_source == "Floor plan" and floorplan is None:
        st.error("Please upload a valid floor plan before generating the concept package.")
    elif render_source == "Uploaded room photos" and not room_photos:
        st.error("Please upload at least one valid room photo before generating.")
    elif render_source == "Floor plan" and not opening_inventory.strip():
        st.error("Please enter the exact opening inventory. This is required to prevent random doors or wall openings.")
    elif render_source == "Floor plan" and not camera_direction.strip():
        st.error("Please specify the camera position and viewing direction so the model does not rearrange the room for composition.")
    else:
        project = ProjectInput(
            client_name=client_name.strip() or "Untitled Project",
            theme=theme,
            house_type=house_type,
            room_scope=room_scope,
            ceiling_height=ceiling_height,
            camera_direction=camera_direction.strip() or "Choose the clearest view that reveals the selected room while following the floor plan",
            room_labels=room_labels.strip() or "Use the room labels visible on the verified plan; do not infer extra rooms.",
            key_dimensions=key_dimensions.strip() or "No dimensions supplied; preserve the plan proportions and do not guess precise measurements.",
            door_window_notes=door_window_notes.strip() or "Use only doors and windows visible on the verified plan.",
            opening_inventory=opening_inventory.strip() or "No opening inventory supplied. Treat every uncertain wall as closed and add no unverified opening.",
            fixed_elements=fixed_elements.strip() or "Preserve all visible fixed and service elements.",
            layout_corrections=layout_corrections.strip() or "No additional corrections; follow the verified plan exactly.",
            notes=notes,
            floorplan=floorplan,
            reference_plan=(make_photo_contact_sheet(room_photos) if render_source == "Uploaded room photos" else (annotated_plan or floorplan)),
            room_photos=room_photos,
            render_source=render_source,
        )
        mood_prompt, render_prompt = build_prompts(project)

        try:
            with st.spinner("Generating mood board..."):
                mood_board = generate_image(mood_prompt)
            spinner_text = (
                "Redesigning the uploaded room photo..."
                if project.render_source == "Uploaded room photos"
                else "Generating 3D concept from the floor plan..."
            )
            with st.spinner(spinner_text):
                render = generate_image(render_prompt, reference=project.reference_plan)

            # Save bytes rather than temporary local images. Streamlit reruns the script when a
            # download button is clicked, but session_state keeps both results available.
            st.session_state.mood_board_bytes = image_download_bytes(mood_board)
            st.session_state.render_bytes = image_download_bytes(render)
            st.session_state.generated_project_name = project.client_name
            st.session_state.saved_mood_prompt = mood_prompt
            st.session_state.saved_render_prompt = render_prompt
            st.session_state.generated_render_source = project.render_source
        except Exception as exc:
            st.error(f"Generation failed: {exc}")

# Display saved results outside the Generate button block so they survive every rerun.
if st.session_state.mood_board_bytes and st.session_state.render_bytes:
    st.success(f"Concept package created for {st.session_state.generated_project_name}.")
    left, right = st.columns(2)
    with left:
        st.subheader("Mood board")
        st.image(st.session_state.mood_board_bytes, use_container_width=True)
        st.download_button(
            "Download mood board",
            data=st.session_state.mood_board_bytes,
            file_name="mood-board.png",
            mime="image/png",
            use_container_width=True,
            key="download_mood_board",
        )
    with right:
        render_title = "Redesigned room rendering" if st.session_state.generated_render_source == "Uploaded room photos" else "3D concept rendering"
        st.subheader(render_title)
        st.image(st.session_state.render_bytes, use_container_width=True)
        st.download_button(
            "Download 3D concept",
            data=st.session_state.render_bytes,
            file_name="3d-concept.png",
            mime="image/png",
            use_container_width=True,
            key="download_3d_concept",
        )

    with st.expander("View prompts used"):
        st.markdown("**Mood-board prompt**")
        st.code(st.session_state.saved_mood_prompt)
        st.markdown("**3D concept prompt**")
        st.code(st.session_state.saved_render_prompt)

    st.warning(
        "AI output is conceptual and may still misread parts of the plan. Verify room dimensions, walls, doors, "
        "windows, structure, services, codes, materials and construction feasibility before presenting it as a final design."
    )
