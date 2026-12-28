
# Building Your Own AI & E-Ink Powered Art Gallery

![https://charnley.github.io/blog/assets/images/eink_art/photos/front_double_landscapes.jpg](https://charnley.github.io/blog/assets/images/eink_art/photos/front_double_landscapes.jpg)


The write-up can be found at [https://charnley.github.io/blog/2025/04/02/e-ink-ai-esp32-local-art-gallery.html](https://charnley.github.io/blog/2025/04/02/e-ink-ai-esp32-local-art-gallery.html)

The different services can be found `/services/*`.

```mermaid
graph TD

    subgraph Desktop [Desktop Computer]
      direction RL
      gpucron@{ shape: rounded, label: "Cron job / CLI" }
      subgraph GPU [GPU]
        llm@{ shape: rounded, label: "Local LLM\n(Ollama)" }
        imggen@{ shape: rounded, label: "Image Gen" }
      end
      gpucron --> GPU
    end

    subgraph HA [Home Assistant]
      database@{ shape: db, label: ".sqlite" }
      canvasserver@{ shape: rounded, label: "Picture\nServer" }
      canvasserver --> database
    end

    subgraph pictures [Picture Frames]

        subgraph esp32 [ESP32]
            esp32eink@{ shape: rounded, label: "E-Ink\nDisplay" }
        end
        subgraph rpi [Raspberry Pi Zero]
            rpieink@{ shape: rounded, label: "E-Ink\nDisplay" }
        end

        canvasserver -- "POST image" --> rpi
        esp32 -- "GET image & schedule" --> canvasserver

    end

    gpucron -- "GET status" --> canvasserver
    gpucron -- "POST prompts & images" --> canvasserver

    classDef default fill: transparent;
    classDef ParentGraph fill: transparent;
    class pictures,HA,Desktop,GPU,esp32,rpi ParentGraph
```


- The **picture server** stores frame groups, schedules, AI prompts, and their associated images in an SQLite database. For our setup, this is hosted on **Home Assistant as an Add-on**, but it could easily run on any Docker hosting service.
- On a schedule (or on demand), the **desktop computer** checks the picture server and uses a **local LLM (Ollama)** to generate prompts from high-level themes, then generates new images on the GPU and uploads them to the server.
- The **ESP32-powered picture frame(s)** wake up, request a picture and their next deep-sleep schedule from the picture server, display the image, and go back to sleep.
- The **Raspberry Pi-powered picture frame(s)** host an API for displaying images and formatted text, receiving scheduled pushes from the picture server as well as live notifications or lists sent directly to the frame.

## Changelog (Since the Blog Post)

The project has evolved significantly since the [April 2025 blog post](https://charnley.github.io/blog/2025/04/02/e-ink-ai-esp32-local-art-gallery.html):

- **Theme-based prompt generation with a local LLM (Ollama)**: Instead of writing explicit image prompts by hand, you can now define high-level themes and let a local language model (via Ollama) automatically generate varied, style-aware prompts tailored to each display's color range. Prompts are automatically cleaned up once their last image is used, and refills can be sized to a time interval (e.g., `"1 week"`, `"3 days"`) calculated from frame cron schedules.
- **Frame groups & API-driven scheduling**: Introduced frame group management (`group` -> `frame` -> `prompt` -> `image`) with per-group prompt rotation, MAC-based frame identification, centralized cron schedules with live reload, and a schedule debugger.
- **Multi-display, resolution & color support**: Generalized Waveshare display handling to support multiple screen sizes, color palettes (including multi-color and red-channel displays), and palette dithering, with configuration-based setup and auto-detection for Raspberry Pi frames.
- **Push frames & rich text rendering**: Added cron-based push updates for Raspberry Pi frames and expanded the frame API with Matplotlib-based text rendering supporting automatic text wrapping, dynamic font sizing, column layouts, QR codes, and Korean/emoji font fallbacks.
- **ESP32 / ESPHome improvements**: Switched ESPHome frames to pull deep-sleep schedules from the server API, as SNTP time-sync was a issue. This also enables updated cron schedule instead of re-flashing.
- **Agent skill support**: Added a `canvas-coordinator-api` skill for querying and managing frames, groups, prompts, schedules, and pushing text directly from AI agents.
- **Stability & Pi Zero fixes**: Fixed EPD memory leaks with a singleton/cleanup handler, hardened SQLite session handling and thread-safe Matplotlib rendering, added `systemd` service tooling, and separated `numba` dependencies for lightweight Raspberry Pi installs.
