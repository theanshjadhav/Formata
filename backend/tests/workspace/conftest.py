import os
import tempfile

storage = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + storage.name + "/test.db", FORMATA_STORAGE=storage.name
)
for name in ("REDIS_URL", "S3_BUCKET", "OPENAI_API_KEY"):
    os.environ.pop(name, None)
