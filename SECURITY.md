# Security

This is a demonstration project. The bundled data is generated.

**What leaves your computer**: only when you click a button. Classifying sends question text to the OpenAI API after removing
email addresses and card, phone and long numbers; names cannot be recognised. Writing a brief sends totals and agent names.
Upload only data you are allowed to send to your model provider.

**Protections**: uploads are limited in size and rows and checked column by column; assumptions are read with a safe YAML
loader and range checks; text from files and from the model is shown as text; downloaded CSV cells cannot run as formulas;
the key is sent only over HTTPS and provider error messages are never shown or logged.

**Known limits**: there is no login. The app listens on localhost only by default. Do not expose it to a network without
authentication in front of it. Categories of your questions are cached in `data/` (git-ignored, readable by you only).

**Secrets**: the model key is read from the environment or a git-ignored `.env` file. CI scans the history for secrets and
checks dependencies and code every push and weekly.

Report a problem by opening a private security advisory on the repository.
