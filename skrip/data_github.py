"""Baca data mentah dari repo privat GitHub langsung ke memori (baca saja).

Tidak ada berkas data yang disimpan di komputer, dan program tidak menulis ke repo.
Login: variabel GITHUB_TOKEN, atau kredensial GitHub yang disimpan Git (Git for Windows).
Cek akses:  python skrip/data_github.py
"""
from __future__ import annotations

import fnmatch
import io
import os
import subprocess
import zipfile
from types import SimpleNamespace

import requests

REPO = os.environ.get("CAFE_DATA_REPO", "Mark2415/data")
CABANG = os.environ.get("CAFE_DATA_BRANCH", "main")


class Berkas:
    """Satu berkas di memori, dipakai seperti pathlib.Path (hanya baca)."""

    def __init__(self, rel: str, isi: bytes | None, urutan: int = 0):
        self.rel, self._isi, self._urutan = rel, isi, urutan
        self.name = rel.rsplit("/", 1)[-1]

    def exists(self) -> bool:
        return self._isi is not None

    def buffer(self) -> io.BytesIO:
        if self._isi is None:
            raise FileNotFoundError(f"Tidak ada di repo data: {self.rel}")
        return io.BytesIO(self._isi)

    def open(self, mode="r", encoding="utf-8", newline=None):
        if mode != "r":
            raise PermissionError("Data mentah hanya boleh dibaca.")
        return io.TextIOWrapper(self.buffer(), encoding=encoding, newline=newline)

    def stat(self):
        # repo tidak membawa waktu ubah: urutan nama dipakai bila ada berkas kembar
        return SimpleNamespace(st_mtime=self._urutan)

    def __lt__(self, lain):
        return self.rel < lain.rel

    def __str__(self):
        return f"github:{REPO}/{self.rel}"

    __repr__ = __str__


class Folder:
    def __init__(self, nama: str, berkas: list[Berkas]):
        self.name, self._berkas = nama, berkas

    def exists(self) -> bool:
        return bool(self._berkas)

    def rglob(self, pola: str):
        return [b for b in self._berkas if fnmatch.fnmatch(b.name.lower(), pola.lower())]

    def __str__(self):
        return f"github:{REPO}/{self.name}"


class RepoData:
    def __init__(self, isi_zip: bytes):
        with zipfile.ZipFile(io.BytesIO(isi_zip)) as z:
            # nama di zip GitHub diawali satu folder pembungkus
            nama = sorted(n for n in z.namelist() if not n.endswith("/"))
            self._berkas = {}
            for i, n in enumerate(nama):
                rel = n.split("/", 1)[1]
                self._berkas[rel] = Berkas(rel, z.read(n), i)

    def berkas(self, rel: str) -> Berkas:
        return self._berkas.get(rel) or Berkas(rel, None)

    def folder(self, nama: str) -> Folder:
        return Folder(nama, sorted(b for r, b in self._berkas.items() if r.startswith(nama + "/")))


def _token() -> str:
    t = os.environ.get("GITHUB_TOKEN")
    if t:
        return t
    try:
        hasil = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                               capture_output=True, text=True, check=True, timeout=300).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError("Login GitHub tidak tersedia. Pasang Git for Windows atau isi variabel GITHUB_TOKEN.") from e
    for baris in hasil.splitlines():
        if baris.startswith("password="):
            return baris.split("=", 1)[1]
    raise RuntimeError("Git tidak memberikan kredensial GitHub.")


def muat_repo() -> RepoData:
    r = requests.get(f"https://api.github.com/repos/{REPO}/zipball/{CABANG}",
                     headers={"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json"},
                     timeout=300)
    if r.status_code != 200:
        raise RuntimeError(f"Repo data tidak bisa dibaca (HTTP {r.status_code}). Periksa akses ke {REPO}.")
    return RepoData(r.content)


if __name__ == "__main__":
    repo = muat_repo()
    print(f"[OK] {REPO}: {len(repo.folder('Kafe').rglob('*.csv'))} ekspor POS, "
          f"{len(repo.folder('cuaca').rglob('*.csv'))} berkas cuaca (hanya di memori)")
