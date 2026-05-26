# @agiprolabs/scrubbing

High-performance, chroma-keying video-to-sequence converter and scroll/mouse-scrubbing engine for modern web interfaces.

This library solves the problem of creating lag-free, high-fidelity interactive video sequence animations on the web. It consists of:
1. **Python CLI Video Converter**: Extracts raw frames, applies chroma-key/luma-key background removal, performs spill suppression and edge decontamination, pre-blends edges to eliminate color fringes, and compresses to optimized RGBA WebP frames.
2. **React Canvas-Based Scrubbing Component**: Smoothly drives sequence drawing using page scroll progress and desktop mouse coordinates, featuring butter-smooth mobile easing and touch-latency layout optimizations.

---

## ⚙️ Prerequisites & Installation

### 1. System Requirements
The CLI converter requires `ffmpeg` to extract frames from video files.

**macOS**:
```bash
brew install ffmpeg
```
**Ubuntu/Debian**:
```bash
sudo apt update && sudo apt install ffmpeg
```

### 2. Python Dependencies
Install `pillow` for image processing:
```bash
pip install pillow
```

### 3. Package Integration
Copy `ScrubbingDeck.jsx` into your React project components directory.

---

## 🛠 Using the Video Converter

Convert any input video to an optimized WebP sequence using the Python script.

```bash
python3 converter.py --input path/to/video.mp4 --output public/assets/sequence --mode chroma-key --bg-blend "#0e0f11" --width 720 --total-frames 98
```

### Argument Guide:
* `--input`: (Required) Path to the raw source video.
* `--output`: Directory where WebP frames will be saved.
* `--mode`: Background removal strategy:
  * `chroma-key`: Key out green/blue screens (applies green-spill suppression).
  * `luma-key`: Key out white or bright light backgrounds (applies mathematical edge white-bleed subtraction).
  * `none`: Simply extracts and resizes frames without removing the background.
* `--bg-blend`: The Hex color code of your target website background (e.g. `"#0e0f11"`). Edges will be blended with this color during decontamination to prevent white or colored outlines (fringing) when displayed.
* `--width`: Target width of the scaled output WebP frames (default: `720`). Height scales proportionally.
* `--feather`: Gaussian blur radius applied to the alpha mask to smooth edges (default: `1`).
* `--total-frames`: Optional frame padding. If the video contains fewer frames than this value, the last frame will be duplicated to fill the sequence.

---

## 💻 Integrating the React Component

Drop the `<ScrubbingDeck />` component into your React app. It maps scroll progress between two anchor sections to the frames and tracks desktop cursor X-coordinates for horizontal scrubbing.

```jsx
import React from 'react';
import ScrubbingDeck from './components/ScrubbingDeck';

export default function HeroSection() {
  return (
    <div style={{ position: 'relative', minHeight: '180vh' }}>
      {/* Scroll anchor start */}
      <section id="hero" style={{ height: '100vh', display: 'flex', alignItems: 'center' }}>
        <h1>Innovative Technology Evolution</h1>
        
        {/* Scrubbing Canvas and Portal */}
        <ScrubbingDeck
          totalFrames={98}
          framePattern="/assets/sequence/frame_{index}.webp"
          canvasWidth={720}
          canvasHeight={1280}
          scrollStartId="hero"
          scrollEndId="about"
          desktopMouseScrub={true}
          fadeScrollRange={120}
          opacityFadeRange={600}
          minOpacity={0.12}
          progressEaseMobile={0.22}
          progressEaseDesktop={0.12}
          placeholderHeight="400px"
        />
      </section>

      {/* Scroll anchor end */}
      <section id="about" style={{ height: '80vh', background: '#0e0f11' }}>
        <h2>Core Capabilities</h2>
      </section>
    </div>
  );
}
```

---

## 🤖 Instructions for AI Coding Agents

When interacting with this codebase or extending the scrubbing logic, follow these architectural constraints:

### 1. Easing & Device Isolation
* **Mobile Easing**: Mobile devices have discrete, momentum-based touch scroll events that trigger in steps. Never set the mobile easing coefficient (`progressEaseMobile`) to `1.0` as this snaps frames and creates a choppy sequence. Keep it around `0.20 - 0.25` (default: `0.22`) to blend scroll increments into fluid animations.
* **Layout Transition Isolation**: Touch scrolling on mobile expects instant alignment with the finger. Conditional styling disables CSS layout transitions (`transition: 'none'`) on the fixed portal container for mobile viewports, tracking coordinates instantly. Keep this active to prevent mobile scroll-lag.
* **Chroma-Key Event Ignorance**: Mobile touch gestures trigger synthetic mouse events. Ignore cursor tracking on devices with screen widths under `1024px` to keep touch scrolling separate from coordinate scrubbing.

### 2. Math & Scrubbing Calculations
* **Coordinate Mapping**: On desktop, the horizontal cursor coordinate maps directly:
  $$\text{mouseProgress} = \frac{\text{clientX}}{\text{window.innerWidth}}$$
  No decay factor is applied to this coordinate. When the cursor remains stationary, target progress remains constant, forcing the character to hold the pose.
* **Linear Blending (fadeScrollRange)**: Interpolate between the mouse coordinate progress and scroll progress at the top of the viewport. Fade mouse influence to `0.0` linearly over a scroll height offset of `120px` (or the configured `fadeScrollRange` value):
  $$\text{influence} = \max\left(0, 1 - \frac{\text{scrollY}}{\text{fadeScrollRange}}\right)$$
  $$\text{target} = (\text{scrollCurve} \times (1 - \text{influence})) + (\text{mouseProgress} \times \text{influence})$$

### 3. Asset Extraction
* **Edge Decontamination Formula**: During white background removal (`luma-key`), semi-transparent edges contain blended white background. Decontaminate edge pixels mathematically before drawing or blending:
  $$\text{Color}_{\text{decontaminated}} = \frac{\text{Color}_{\text{observed}} - (1 - \alpha) \times 255}{\alpha}$$
* **Spill Suppression**: For `chroma-key` green-screen extraction, replace the green channel of any pixel where `g > max(r, b)` with `max(r, b)` to remove green halo reflections.
