import os
import re
import gradio as gr
import roop.globals
import roop.utilities as util
import ui.globals
from roop.capturer import get_video_frame, get_image_frame
from roop.ProcessOptions import ProcessOptions
from ui.tabs.faceswap_tab import (
    translate_swap_mode, 
    index_of_no_face_action, 
    map_mask_engine, 
    get_gradio_output_format
)

# Cache for extracted faces data in the key moments preview
extracted_faces_cache = {}
selected_face_index_cache = {}

def keymoments_tab():
    with gr.Tab("⏱ Key Moments"):
        with gr.Row(variant='panel'):
            with gr.Column(scale=2):
                gr.Markdown("""
                ### ⏱ Key Moments Video Preview
                Select a video file and upload source images/facesets. Paste up to 6 key moment frame numbers to preview them simultaneously in a 2x3 grid below.
                """)
                with gr.Row():
                    key_destfiles = gr.Files(
                        label='Target Video', 
                        file_count="single", 
                        file_types=["video"], 
                        elem_id='key_filelist', 
                        height=160
                    )
                    key_srcfiles = gr.Files(
                        label='Source Images or Facesets', 
                        file_count="multiple", 
                        file_types=["image", ".fsz", ".webp"], 
                        elem_id='key_srclist', 
                        height=160
                    )
            with gr.Column(scale=2):
                key_moments_input = gr.Textbox(
                    label="Frame Numbers (comma, space, or newline separated)",
                    placeholder="e.g., 100, 250, 420, 600, 850, 1100",
                    lines=3,
                    interactive=True
                )
                with gr.Row():
                    fake_preview = gr.Checkbox(label="Face swap preview stills", value=False)
                    bt_fetch_previews = gr.Button("🔄 Fetch Previews", variant='primary')
        
        previews = []
        use_buttons = []
        select_rows = []
        select_galleries = []
        confirm_buttons = []

        # We will create 6 preview columns in 3 rows (2 columns per row)
        for row_idx in range(3):
            with gr.Row():
                for col_idx in range(2):
                    i = row_idx * 2 + col_idx
                    with gr.Column(scale=1):
                        img = gr.Image(label=f"Moment {i+1}", height=288, interactive=False, visible=True, format=get_gradio_output_format())
                        previews.append(img)
        
        preview_outputs = previews

        # Global button to extract faces from all key frames
        with gr.Row():
            bt_use_all_faces = gr.Button("Use faces from all frames", variant='primary', size='sm')
            bt_use_all_faces.click(fn=on_use_all_faces_click, inputs=[key_destfiles, key_moments_input], outputs=[ui.globals.ui_target_faces])

        def get_preview_inputs():
            return [
                ui.globals.ui_selected_swap_model,
                key_destfiles,
                fake_preview,
                ui.globals.ui_selected_enhancer,
                ui.globals.ui_selected_face_detection,
                ui.globals.ui_max_face_distance,
                ui.globals.ui_blend_ratio,
                ui.globals.ui_selected_mask_engine,
                ui.globals.ui_clip_text,
                ui.globals.ui_no_face_action,
                ui.globals.ui_vr_mode,
                ui.globals.ui_autorotate,
                ui.globals.ui_maskimage,
                ui.globals.ui_chk_showmaskoffsets,
                ui.globals.ui_chk_restoreoriginalmouth,
                ui.globals.ui_num_swap_steps,
                ui.globals.ui_upscale,
                key_moments_input
            ]

        # Connect events
        bt_fetch_previews.click(
            fn=on_key_moments_preview_changed,
            inputs=get_preview_inputs(),
            outputs=previews
        )
        fake_preview.change(
            fn=on_key_moments_preview_changed,
            inputs=get_preview_inputs(),
            outputs=preview_outputs
        )
        key_moments_input.submit(
            fn=on_key_moments_preview_changed,
            inputs=get_preview_inputs(),
            outputs=preview_outputs
        )
        key_destfiles.change(
            fn=on_key_moments_preview_changed,
            inputs=get_preview_inputs(),
            outputs=preview_outputs
        )

        def on_key_srcfiles_changed(srcfiles):
            from ui.tabs.faceswap_tab import on_srcfile_changed
            on_srcfile_changed(srcfiles)

        key_srcfiles.change(
            fn=on_key_srcfiles_changed,
            inputs=key_srcfiles,
            outputs=[]
        ).success(
            fn=on_key_moments_preview_changed,
            inputs=get_preview_inputs(),
            outputs=preview_outputs
        )


def on_key_moments_preview_changed(swap_model, files, fake_preview, enhancer, detection, face_distance, blend_ratio,
                                    selected_mask_engine, clip_text, no_face_action, vr_mode, auto_rotate, maskimage, show_face_area, restore_original_mouth, num_steps, upsample,
                                    moments_text, progress=gr.Progress()):
    # Debug: indicate function called
    gr.Info('Fetching key moment previews...')

    import ui.tabs.faceswap_tab

    progress(0, desc="⏱ Preparing key moment previews...")
    
    if files is None or len(files) == 0:
        return [gr.update(value=None, label=f"Moment {i+1}") for i in range(6)]

    preview_file = files[0] if isinstance(files, list) else files
    if preview_file is None:
        return [gr.update(value=None, label=f"Moment {i+1}") for i in range(6)]
        
    filename = preview_file.name if hasattr(preview_file, "name") else (preview_file.path if hasattr(preview_file, "path") else str(preview_file))

    # Parse moments
    frame_numbers = []
    if moments_text:
        frame_numbers = [int(x) for x in re.findall(r'\d+', moments_text)]
    frame_numbers = frame_numbers[:6]

    if len(frame_numbers) == 0:
        progress(1.0, desc="✅ No frame numbers provided.")
        return [gr.update(value=None, label=f"Moment {i+1} (No Frame)") for i in range(6)]

    progress(0.05, desc=f"📂 Opening video — extracting {len(frame_numbers)} frame(s)...")

    results = []
    for i in range(6):
        if i >= len(frame_numbers):
            results.append(gr.update(value=None, label=f"Moment {i+1} (No Frame)"))
            continue
            
        frame_num = max(1, frame_numbers[i])
        
        progress((0.1 + i * 0.8 / max(len(frame_numbers), 1)), desc=f"⏱ Loading Moment {i+1} of {len(frame_numbers)} (Frame {frame_num})...")
        
        if util.is_video(filename) or filename.lower().endswith('gif'):
            current_frame = get_video_frame(filename, frame_num)
        else:
            current_frame = get_image_frame(filename)
            
        if current_frame is None:
            results.append(gr.update(value=None, label=f"Moment {i+1} (Frame {frame_num} - Error/Empty)"))
            continue
            
        if not fake_preview or len(roop.globals.INPUT_FACESETS) < 1:
            results.append(gr.update(value=util.convert_to_gradio(current_frame), label=f"Moment {i+1} (Frame {frame_num})"))
            continue
            
        # Perform face swapping!
        progress((i + 0.5) / 6.0, desc=f"🎭 Face Swapping Moment {i+1} (Frame {frame_num})...")
        from roop.core import live_swap, get_processing_plugins

        
        roop.globals.face_swap_mode = translate_swap_mode(detection)
        roop.globals.selected_enhancer = enhancer
        roop.globals.distance_threshold = face_distance
        roop.globals.blend_ratio = blend_ratio
        roop.globals.no_face_action = index_of_no_face_action(no_face_action)
        roop.globals.vr_mode = vr_mode
        roop.globals.autorotate_faces = auto_rotate
        roop.globals.subsample_size = int(upsample[:3])

        mask_engine = map_mask_engine(selected_mask_engine, clip_text)

        roop.globals.execution_threads = roop.globals.CFG.max_threads
        
        face_index = ui.tabs.faceswap_tab.SELECTED_INPUT_FACE_INDEX
        if len(roop.globals.INPUT_FACESETS) <= face_index:
            face_index = 0
            
        layers = None
        if maskimage is not None and isinstance(maskimage, dict):
            layers = maskimage.get("layers")
        mask = layers[0] if layers is not None else None
            
        options = ProcessOptions(
            swap_model, 
            get_processing_plugins(mask_engine), 
            roop.globals.distance_threshold, 
            roop.globals.blend_ratio,
            roop.globals.face_swap_mode, 
            face_index, 
            clip_text, 
            maskimage, 
            num_steps, 
            roop.globals.subsample_size, 
            show_face_area, 
            restore_original_mouth
        )

        swapped_frame = live_swap(current_frame, options)
        if swapped_frame is not None:
            results.append(gr.update(value=util.convert_to_gradio(swapped_frame), label=f"Moment {i+1} (Frame {frame_num} - Swapped)"))
        else:
            results.append(gr.update(value=util.convert_to_gradio(current_frame), label=f"Moment {i+1} (Frame {frame_num} - Swap Failed)"))
            
    progress(1.0, desc="✅ All key moment previews loaded.")
    return results


# Added global face extraction function
def on_use_all_faces_click(files, moments_text, progress=gr.Progress()):
    """Extract faces from all key frames sequentially and add to target gallery."""
    from roop.face_util import extract_face_images
    progress(0, desc="🔍 Preparing to extract faces from all key frames...")
    if files is None or len(files) == 0:
        gr.Info("No video selected!")
        return None
    preview_file = files[0] if isinstance(files, list) else files
    filename = preview_file.name if hasattr(preview_file, "name") else (preview_file.path if hasattr(preview_file, "path") else str(preview_file))
    # Parse moments
    frame_numbers = []
    if moments_text:
        frame_numbers = [int(x) for x in re.findall(r'\d+', moments_text)]
    frame_numbers = frame_numbers[:6]
    if not frame_numbers:
        progress(1.0, desc="⚠️ No frame numbers provided.")
        return None
    total = len(frame_numbers)
    added = 0
    for idx, fr in enumerate(frame_numbers):
        progress(idx/total, desc=f"⏱ Extracting faces from frame {fr} ({idx+1}/{total})...")
        face_data = extract_face_images(filename, (True, fr))
        for f_idx, (face, img) in enumerate(face_data):
            roop.globals.TARGET_FACES.append(face)
            ui.globals.ui_target_thumbs.append(util.convert_to_gradio(img))
            added += 1
    progress(1.0, desc=f"✅ Added {added} faces from {total} frames.")
    return ui.globals.ui_target_thumbs


def on_use_face_click(idx, files, moments_text, progress=gr.Progress()):
    global extracted_faces_cache

    progress(0, desc="🔍 Preparing to extract face from frame...")
    
    if files is None or len(files) == 0:
        gr.Info("No video selected!")
        return gr.Row(visible=False), None, gr.update()

    preview_file = files[0] if isinstance(files, list) else files
    if preview_file is None:
        gr.Info("No video selected!")
        return gr.Row(visible=False), None, gr.update()
        
    filename = preview_file.name if hasattr(preview_file, "name") else (preview_file.path if hasattr(preview_file, "path") else str(preview_file))

    # Parse moments
    frame_numbers = []
    if moments_text:
        frame_numbers = [int(x) for x in re.findall(r'\d+', moments_text)]
    
    if idx >= len(frame_numbers):
        gr.Info("No frame number defined for this preview!")
        return gr.Row(visible=False), None, gr.update()
        
    frame_num = max(1, frame_numbers[idx])

    progress(0.3, desc=f"🎬 Seeking to frame {frame_num} in video...")
    
    # Extract face images
    from roop.face_util import extract_face_images

    progress(0.6, desc=f"👤 Detecting faces in frame {frame_num}...")
    face_data = extract_face_images(filename, (True, frame_num))
    
    if len(face_data) == 0:
        progress(1.0, desc="⚠️ No faces found in this frame.")
        gr.Info("No faces detected in this frame!")
        return gr.Row(visible=False), None, gr.update()
        
    # Store in cache
    extracted_faces_cache[idx] = face_data
    
    # If 1 face is found, add directly to targets and return target_faces update
    if len(face_data) == 1:
        face = face_data[0][0]
        face_img = face_data[0][1]
        
        progress(0.9, desc="➕ Adding face to Target Faces Gallery...")
        roop.globals.TARGET_FACES.append(face)
        ui.globals.ui_target_thumbs.append(util.convert_to_gradio(face_img))
        progress(1.0, desc="✅ Face added to Target Faces Gallery!")
        gr.Info("Added 1 face to Target Faces Gallery!")
        
        return gr.Row(visible=False), None, gr.update(value=ui.globals.ui_target_thumbs)

    progress(1.0, desc=f"✅ Found {len(face_data)} faces — please select one below.")
    # If multiple faces are found, show selection row
    thumbs = [util.convert_to_gradio(f[1]) for f in face_data]
    return gr.Row(visible=True), thumbs, gr.update()


def on_select_face_in_gallery(evt: gr.SelectData, idx):
    global selected_face_index_cache
    selected_face_index_cache[idx] = evt.index


def on_confirm_face_click(idx):
    global extracted_faces_cache, selected_face_index_cache
    
    face_idx = selected_face_index_cache.get(idx, 0)
    face_data = extracted_faces_cache.get(idx)
    
    if face_data and face_idx < len(face_data):
        face = face_data[face_idx][0]
        face_img = face_data[face_idx][1]
        
        roop.globals.TARGET_FACES.append(face)
        ui.globals.ui_target_thumbs.append(util.convert_to_gradio(face_img))
        gr.Info("Added selected face to Target Faces Gallery!")
        
        return gr.Row(visible=False), gr.update(value=ui.globals.ui_target_thumbs)
        
    return gr.Row(visible=False), gr.update()
