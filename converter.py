#!/usr/bin/env python3
import os
import sys
import shutil
import argparse
import subprocess
from PIL import Image, ImageFilter

def check_dependencies():
    """Verify that required system and Python dependencies are present."""
    if not shutil.which("ffmpeg"):
        print("Error: 'ffmpeg' command line utility is not installed or not in PATH.", file=sys.stderr)
        print("Install ffmpeg via Homebrew: brew install ffmpeg", file=sys.stderr)
        sys.exit(1)
    
    try:
        import PIL
    except ImportError:
        print("Error: 'pillow' Python library is not installed.", file=sys.stderr)
        print("Install it using: pip install pillow", file=sys.stderr)
        sys.exit(1)

def parse_hex_color(hex_str):
    """Convert hex string (e.g. '#0e0f11' or '0e0f11') to RGB tuple."""
    hex_str = hex_str.lstrip('#')
    if len(hex_str) != 6:
        raise ValueError(f"Invalid hex color format: {hex_str}")
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))

def process_chroma_key(img, bg_blend_rgb, greenness_min=5, greenness_max=20, feather=1):
    """
    Chroma-keys green-screen backgrounds.
    Applies color decontamination to suppress green spill and pre-blends edges with target background.
    """
    w, h = img.size
    pixels = img.load()
    
    # Create mask: 255 for foreground, 0 for background
    mask = Image.new('L', (w, h), 255)
    mask_pixels = mask.load()
    
    # Decontaminated color buffer
    decon_img = img.copy()
    decon_pixels = decon_img.load()
    
    for y in range(h):
        for x in range(w):
            r, g, b = pixels[x, y]
            
            # Greenness metric: how much green exceeds red and blue
            greenness = g - max(r, b)
            
            if greenness >= greenness_max:
                alpha = 0
            elif greenness <= greenness_min:
                alpha = 255
            else:
                t = (greenness - greenness_min) / (greenness_max - greenness_min)
                alpha = int(255 * (1.0 - t))
                
            mask_pixels[x, y] = alpha
            
            # Spill suppression: replace green channel with max of red/blue on foreground/edges
            if g > max(r, b):
                g_decon = max(r, b)
                decon_pixels[x, y] = (r, g_decon, b)
                
    # Apply feathering/blur to mask for smooth edges
    if feather > 0:
        mask_feathered = mask.filter(ImageFilter.GaussianBlur(feather))
    else:
        mask_feathered = mask.copy()
        
    # Pre-blend edges with target background if specified
    if bg_blend_rgb:
        mask_feat_pixels = mask_feathered.load()
        decon_pixels_final = decon_img.load()
        br, bg, bb = bg_blend_rgb
        
        for y in range(h):
            for x in range(w):
                alpha = mask_feat_pixels[x, y]
                if alpha == 0:
                    decon_pixels_final[x, y] = (br, bg, bb)
                elif alpha < 255:
                    a = alpha / 255.0
                    r, g, b = decon_pixels_final[x, y]
                    r_blend = int(r * a + br * (1 - a))
                    g_blend = int(g * a + bg * (1 - a))
                    b_blend = int(b * a + bb * (1 - a))
                    decon_pixels_final[x, y] = (r_blend, g_blend, b_blend)
                    
    # Combine original image (decontaminated) with the alpha mask
    rgba = decon_img.convert('RGBA')
    rgba.putalpha(mask_feathered)
    return rgba

def process_luma_key(img, bg_blend_rgb, brightness_threshold=240, tolerance=15, feather=1):
    """
    Luma-keys bright white/light backgrounds.
    Applies color decontamination and pre-blends edges with target background.
    """
    w, h = img.size
    pixels = img.load()
    
    # Create mask
    mask = Image.new('L', (w, h), 255)
    mask_pixels = mask.load()
    
    decon_img = img.copy()
    decon_pixels = decon_img.load()
    
    for y in range(h):
        for x in range(w):
            r, g, b = pixels[x, y]
            brightness = sum((r, g, b)) / 3.0
            
            # Simple linear luma key
            low_cutoff = brightness_threshold - tolerance
            high_cutoff = brightness_threshold + tolerance
            
            if brightness >= high_cutoff:
                alpha = 0
            elif brightness <= low_cutoff:
                alpha = 255
            else:
                t = (brightness - low_cutoff) / (high_cutoff - low_cutoff)
                alpha = int(255 * (1.0 - t))
                
            mask_pixels[x, y] = alpha
            
            # Color decontamination: subtract background color contributions from alpha edges
            if alpha > 0 and alpha < 255:
                a = alpha / 255.0
                # Decontaminate assuming background was pure white (255)
                r_decon = max(0, min(255, int((r - (1 - a) * 255) / a)))
                g_decon = max(0, min(255, int((g - (1 - a) * 255) / a)))
                b_decon = max(0, min(255, int((b - (1 - a) * 255) / a)))
                decon_pixels[x, y] = (r_decon, g_decon, b_decon)
                
    # Apply feathering/blur to mask for smooth edges
    if feather > 0:
        mask_feathered = mask.filter(ImageFilter.GaussianBlur(feather))
    else:
        mask_feathered = mask.copy()
        
    # Pre-blend edges with target background if specified
    if bg_blend_rgb:
        mask_feat_pixels = mask_feathered.load()
        decon_pixels_final = decon_img.load()
        br, bg, bb = bg_blend_rgb
        
        for y in range(h):
            for x in range(w):
                alpha = mask_feat_pixels[x, y]
                if alpha == 0:
                    decon_pixels_final[x, y] = (br, bg, bb)
                elif alpha < 255:
                    a = alpha / 255.0
                    r, g, b = decon_pixels_final[x, y]
                    r_blend = int(r * a + br * (1 - a))
                    g_blend = int(g * a + bg * (1 - a))
                    b_blend = int(b * a + bb * (1 - a))
                    decon_pixels_final[x, y] = (r_blend, g_blend, b_blend)
                    
    # Combine original image (decontaminated) with the alpha mask
    rgba = decon_img.convert('RGBA')
    rgba.putalpha(mask_feathered)
    return rgba

def process_frame(src_path, dest_path, mode, bg_blend_rgb, target_width, feather):
    img = Image.open(src_path)
    if img.mode != 'RGB':
        img = img.convert('RGB')
        
    if mode == 'chroma-key':
        rgba = process_chroma_key(img, bg_blend_rgb, feather=feather)
    elif mode == 'luma-key':
        rgba = process_luma_key(img, bg_blend_rgb, feather=feather)
    else:
        rgba = img.convert('RGBA')
        
    # Resize keeping aspect ratio
    w, h = rgba.size
    target_height = int(h * (target_width / w))
    resized = rgba.resize((target_width, target_height), Image.Resampling.LANCZOS)
    
    # Save optimized WebP
    resized.save(dest_path, 'WEBP', quality=90)

def main():
    check_dependencies()
    
    parser = argparse.ArgumentParser(
        description="Scrubbing Video-to-Sequence Converter: Extract, Chroma-key, Decontaminate, and WebP Compress frames."
    )
    parser.add_argument("--input", required=True, help="Path to input video file (e.g. video.mp4)")
    parser.add_argument("--output", default="output_sequence", help="Path to output directory (default: output_sequence)")
    parser.add_argument("--mode", choices=["chroma-key", "luma-key", "none"], default="none",
                        help="Keying mode. chroma-key (green-screen), luma-key (white background), none (standard resize)")
    parser.add_argument("--bg-blend", help="Target website background color in hex (e.g. '#0e0f11') to pre-blend edges")
    parser.add_argument("--width", type=int, default=720, help="Target width of frames in pixels (default: 720)")
    parser.add_argument("--feather", type=int, default=1, help="Edge feathering Gaussian blur radius (default: 1)")
    parser.add_argument("--total-frames", type=int, help="Optional padding count to pad/stretch last frame to a target count")
    
    args = parser.parse_args()
    
    bg_blend_rgb = parse_hex_color(args.bg_blend) if args.bg_blend else None
    
    # Setup directories
    output_dir = args.output
    temp_dir = os.path.join(output_dir, "temp_raw_frames")
    
    if os.path.exists(output_dir):
        print(f"Cleaning output directory: {output_dir}")
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)
    
    print(f"Extracting raw frames from {args.input} using ffmpeg...")
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-i", args.input,
        "-q:v", "2",
        os.path.join(temp_dir, "frame_%03d.jpg")
    ]
    
    try:
        subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        print("Error running ffmpeg. Make sure the input video is valid.", file=sys.stderr)
        shutil.rmtree(temp_dir)
        sys.exit(1)
        
    extracted = sorted([f for f in os.listdir(temp_dir) if f.startswith("frame_") and f.endswith(".jpg")])
    num_frames = len(extracted)
    print(f"Successfully extracted {num_frames} frames.")
    
    if num_frames == 0:
        print("Error: No frames extracted.", file=sys.stderr)
        shutil.rmtree(temp_dir)
        sys.exit(1)
        
    print(f"Processing sequence using mode: {args.mode}...")
    for idx, filename in enumerate(extracted):
        frame_num = filename.split('_')[1].split('.')[0]
        src_path = os.path.join(temp_dir, filename)
        dest_path = os.path.join(output_dir, f"frame_{frame_num}.webp")
        
        process_frame(src_path, dest_path, args.mode, bg_blend_rgb, args.width, args.feather)
        
        if (idx + 1) % 10 == 0 or (idx + 1) == num_frames:
            print(f"Processed {idx + 1}/{num_frames} frames...")
            
    # Pad last frame if target number is set
    if args.total_frames and args.total_frames > num_frames:
        last_frame_num = int(extracted[-1].split('_')[1].split('.')[0])
        print(f"Padding sequence: duplicating frame_{last_frame_num:03d}.webp to reach {args.total_frames} frames...")
        last_webp = os.path.join(output_dir, f"frame_{last_frame_num:03d}.webp")
        for i in range(last_frame_num + 1, args.total_frames + 1):
            shutil.copyfile(last_webp, os.path.join(output_dir, f"frame_{i:03d}.webp"))
            
    print("Cleaning up temporary raw assets...")
    shutil.rmtree(temp_dir)
    print(f"Chroma-key sequence generated successfully at: {output_dir}")

if __name__ == "__main__":
    main()
