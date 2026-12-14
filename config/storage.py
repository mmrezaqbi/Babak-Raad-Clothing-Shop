"""Static files with content-hashed names and ready-made gzip copies (used when STATIC_MANIFEST=True)."""
import gzip

from django.contrib.staticfiles.storage import ManifestStaticFilesStorage
from django.core.files.base import ContentFile

COMPRESSIBLE = (".css", ".js", ".svg", ".json", ".txt", ".map")


class CompressedManifestStorage(ManifestStaticFilesStorage):
    manifest_strict = False      # an unlisted file is served under its plain name instead of raising an error

    def post_process(self, paths, dry_run=False, **options):
        names = set()
        for name, hashed, processed in super().post_process(paths, dry_run, **options):
            if not isinstance(processed, Exception):
                names.update(n for n in (name, hashed) if n and n.endswith(COMPRESSIBLE))
            yield name, hashed, processed
        if dry_run:
            return
        for name in names:
            with self.open(name) as source:
                data = source.read()
            if self.exists(name + ".gz"):
                self.delete(name + ".gz")
            self._save(name + ".gz", ContentFile(gzip.compress(data, 9, mtime=0)))
