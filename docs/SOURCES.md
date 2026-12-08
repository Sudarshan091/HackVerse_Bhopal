# Sources

Reviewed 8 December 2026.

## Gemini

- Google’s Gemini developer documentation describes multimodal requests and structured responses. [Gemini API documentation](https://ai.google.dev/gemini-api/docs)
- The image guide covers passing image data directly to Gemini. [Image understanding](https://ai.google.dev/gemini-api/docs/image-understanding)
- The structured output guide describes JSON Schema and validation with Pydantic. [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- The verified model supports image input and structured output. [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)

## Indian waste guidance

- The Solid Waste Management Rules, 2026 took effect on 1 April 2026. They specify wet, dry, sanitary and special-care segregation streams. Unbin uses these streams as a reference for general household guidance and directs users to local instructions for handover. [Official Gazette](https://egazette.gov.in/WriteReadData/2026/269620.pdf#page=79) · [CPCB solid waste portal](https://www.swm.cpcb.gov.in/) · [Ministry summary](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2246814&lang=1&reg=6)
- CPCB registration guidance supports the app’s dedicated handling route for discarded electronics under the E-Waste (Management) Rules, 2022. [CPCB directions](https://cpcb.nic.in/openpdffile.php?id=UHVibGljYXRpb25GaWxlLzQ1NDNfMTcwOTAzODQ4OF9tZWRpYXBob3RvMTA1NjAucGRm) · [E-waste portal](https://eprewastecpcb.in/)
- CPCB’s battery waste portal lists the Battery Waste Management Rules, 2022, amendments, and collection and handling guidance. The app uses a dedicated battery route and refers users to authorized collection. [CPCB battery waste portal](https://eprbattery.cpcb.gov.in/)
- The United States Environmental Protection Agency’s household lithium-ion battery guidance explains that crushing or damaging batteries in municipal recycling can cause fires, and directs people with damaged batteries to the manufacturer for handling guidance. This supports the battery precautions. Indian collection routes follow CPCB and local guidance. [Used lithium-ion batteries](https://www.epa.gov/recycle/used-lithium-ion-batteries)

## Demo photography and artwork

- The live integration check used a real photograph of an open cardboard box by Arnold Reinhold. Licensed under CC BY-SA 3.0. The app resized and normalized it in memory for inference. [Wikimedia Commons photograph](https://commons.wikimedia.org/wiki/File:Box.agr.jpg) · [CC BY-SA 3.0 license](https://creativecommons.org/licenses/by-sa/3.0/)
- The scan-page photograph-style artwork is saved as `static/images/second-life.webp`. It was created with built-in ImageGen and converted to WebP for delivery.

### Hero image prompt

> Create a photographic editorial hero image for a premium sustainable living and circular economy web app. Wide horizontal 3:2 crop. A carefully art-directed still life of everyday objects worth recovering: a deep moss-green glass bottle lying diagonally on its side, a well-used ivory ceramic cup, a small stack of unprinted corrugated kraft cardboard, and folded natural linen. Arrange objects in a compact sculptural composition fully in frame, on a warm pale sage tabletop with the same color seamless backdrop. Strong but soft afternoon sun from upper left, natural directional shadows, subtle analogue film grain, photographed from 35 degrees above like an independent design magazine. Palette soft sage, dark forest glass, oat and warm paper. Make the bottle and paper dominant, preserve simple negative space around edges for responsive cropping. No people, no plants, no text or logos, no watermarks, no graphic overlays. The composition should feel tactile and imperfect, elevated but recognizable.
