## Learned User Preferences

- The person setting this up is not the daily user. Teammates need short, non-technical steps, and many of them do not already have Python installed.
- The job is cleaning Claude-generated blog exports: PDF and Word files that may or may not contain images. Leave the article text as written.
- Share a local zip so each teammate runs their own copy. Do not treat a hosted site or one shared computer as the team workflow.

## Learned Workspace Facts

- Team usage is the local Flask app in `server/` (`start_server.bat` and the browser upload page). It is not a Netlify app. The first run installs dependencies and needs internet, and the console window must stay open while the page is in use.
- Teammates need Python 3.11 or newer from python.org with "Add python.exe to PATH" before `start_server.bat` will start.
- Blog uploads use "Visible marks and metadata". Word and PDF uploads clear document properties and clean pictures inside the file. They do not rewrite the article. Old `.doc` files must be saved as `.docx` first.
- Invisible SynthID is Google's mark (Gemini and Veo) and needs PyTorch plus an NVIDIA CUDA GPU. Claude blog files are cleaned by visible-mark removal and metadata stripping, not by SynthID removal.
- Each person runs the unzipped folder on their own computer. Files stay on that computer.
