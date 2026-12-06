"""Local stand-in for azure.storage.blob.ContainerClient (replication shim).

The notebook TartanAir_Sample.ipynb reads the dataset from the Azure container
https://tartanair.blob.core.windows.net/tartanair-release1, which no longer
exists (DNS does not resolve, checked 2026-12). This shim implements the four
calls the notebook uses (walk_blobs, list_blobs, get_blob_client().download_blob()
.content_as_bytes()) over a local directory with the same layout, given by
$TARTANAIR_LOCAL_ROOT (default /data/tartanair). Blob names are paths relative
to that root, exactly as in the Azure container.
"""
import os


class _Blob(object):
    def __init__(self, name):
        self.name = name


class _Download(object):
    def __init__(self, path):
        self._path = path

    def content_as_bytes(self):
        with open(self._path, "rb") as f:
            return f.read()

    def readall(self):
        return self.content_as_bytes()


class _BlobClient(object):
    def __init__(self, root, blob):
        self._path = os.path.join(root, blob)

    def download_blob(self):
        if not os.path.isfile(self._path):
            raise FileNotFoundError(self._path)
        return _Download(self._path)


class ContainerClient(object):
    def __init__(self, account_url=None, container_name=None, credential=None, **kw):
        self.root = os.environ.get("TARTANAIR_LOCAL_ROOT", "/data/tartanair")
        print("[azure-shim] serving container %r from local dir %s" % (container_name, self.root))

    def walk_blobs(self, name_starts_with="", delimiter="/"):
        d = os.path.join(self.root, name_starts_with)
        if not os.path.isdir(d):
            return
        for e in sorted(os.listdir(d)):
            p = os.path.join(d, e)
            yield _Blob(name_starts_with + e + ("/" if os.path.isdir(p) else ""))

    def list_blobs(self, name_starts_with=""):
        d = os.path.join(self.root, name_starts_with)
        if not os.path.isdir(d):
            return
        for dp, _, fs in os.walk(d):
            for f in sorted(fs):
                yield _Blob(os.path.relpath(os.path.join(dp, f), self.root))

    def get_blob_client(self, blob):
        return _BlobClient(self.root, blob)
