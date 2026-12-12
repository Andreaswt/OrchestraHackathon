# Video rendering

Reel Room defaults to 15-second reels at 1080p, 9:16, with generated audio via [Wan 3.0 on fal](https://fal.ai/models/alibaba/wan-3.0/text-to-video). Set a different project length in chat, for example “Make them 8 seconds.” The brief shows the saved length before approval and each queued render records its target duration. The project accepts whole seconds from 1 to 15. A one-second clip uses [PixVerse V6](https://fal.ai/models/fal-ai/pixverse/v6/text-to-video), which supports that length.

At fal’s listed 1080p rate, a 15-second reel costs about $3. Wan 3.0 ranked third in the December 2026 [Artificial Analysis text-to-video arena with audio](https://artificialanalysis.ai/video/leaderboard/text-to-video). For comparison, [Kling 4.0](https://fal.ai/models/kling/v4/text-to-video) costs about $3.53 for 15 seconds at 1080p. [Seedance 2.5](https://fal.ai/seedance-2.5) costs about $7.10 even at 720p. [Veo 3.1](https://fal.ai/models/fal-ai/veo3.1/api) offers up to eight seconds in a single request.

The render prompt follows the draft’s visible hook, scene and payoff with synced ambient sound and continuity across angles. Longer reels use Wan’s enhanced reasoning mode. Selected PANO references inform the format cues in the brief and drafts. The optional retention estimate uses the draft description and runs separately from rendering.
