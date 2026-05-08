import requests
from bs4 import BeautifulSoup
from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Static, Input, ProgressBar
from textual.containers import Horizontal
from textual.reactive import reactive
from textual import events
import asyncio

PAGE_SIZE = 40
#BASE_URL = https://le6-1-103at400.pulsedmedia.com/public-indexx/1769944896/domainlists/public/

def fetch_files(base_url):
    try:
        res = requests.get(base_url, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        files = []

        for link in soup.find_all("a"):
            href = link.get("href")

            if href and not href.startswith("?") and href != "../":
                files.append(href)

        return files

    except Exception:
        return []


class FileBrowser(App):

    CSS = """
    Screen {
        layout: vertical;
    }

    #main {
        layout: horizontal;
        height: 1fr;
    }

    #left, #right {
        width: 1fr;
        border: solid green;
        padding: 1;
    }

    #info {
        height: 3;
        border: solid cyan;
        content-align: center middle;
        background: $accent;
    }

    Input {
        dock: bottom;
    }

    ProgressBar {
        width: 100%;
        margin: 1;
    }
    """

    files = []
    filtered = reactive([])
    cursor = reactive(0)
    page = reactive(0)

    def __init__(self, base_url, **kwargs):
        super().__init__(**kwargs)
        self.base_url = base_url

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Loading data...", id="info")

        with Horizontal(id="main"):
            yield Static(id="left")
            yield Static(id="right")

        yield Input(
            placeholder="🔎 Search file... (Type to filter, Esc to focus list)"
        )

        yield Footer()

    async def on_mount(self):
        self.files = await asyncio.to_thread(fetch_files, self.base_url)
        self.filtered = self.files
        self.refresh_view()

    def refresh_view(self):

        if not self.filtered:
            self.query_one("#left", Static).update("No files found.")
            self.query_one("#right", Static).update("")
            return

        start_index = self.page * PAGE_SIZE
        chunk = self.filtered[start_index:start_index + PAGE_SIZE]

        left_data = chunk[:20]
        right_data = chunk[20:40]

        def render_column(data, column_start_offset):
            lines = []

            for i, f in enumerate(data):
                actual_idx = column_start_offset + i
                pointer = "👉 " if actual_idx == self.cursor else "   "

                lines.append(f"{pointer}{actual_idx + 1:03d}. {f}")

            return "\n".join(lines)

        self.query_one("#left", Static).update(
            render_column(left_data, start_index)
        )

        self.query_one("#right", Static).update(
            render_column(right_data, start_index + 20)
        )

        self.query_one("#info", Static).update(
            f"[Page {self.page + 1}] | "
            f"Total: {len(self.filtered)} | "
            f"Pos: {self.cursor + 1}"
        )

    async def on_key(self, event: events.Key):

        if not self.filtered:
            return

        max_idx = len(self.filtered) - 1

        if event.key == "down":
            self.cursor = min(self.cursor + 1, max_idx)

        elif event.key == "up":
            self.cursor = max(self.cursor - 1, 0)

        elif event.key == "right":
            self.cursor = min(self.cursor + 20, max_idx)

        elif event.key == "left":
            self.cursor = max(self.cursor - 20, 0)

        elif event.key == "pagedown":
            self.cursor = min(self.cursor + PAGE_SIZE, max_idx)

        elif event.key == "pageup":
            self.cursor = max(self.cursor - PAGE_SIZE, 0)

        elif event.key == "enter":
            self.run_worker(self.download_selected())

        self.page = self.cursor // PAGE_SIZE
        self.refresh_view()

    async def on_input_changed(self, event: Input.Changed):

        keyword = event.value.lower()

        self.filtered = [
            f for f in self.files
            if keyword in f.lower()
        ]

        self.cursor = 0
        self.page = 0

        self.refresh_view()

    async def download_selected(self):

        if not self.filtered:
            return

        filename = self.filtered[self.cursor]
        url = self.base_url + filename

        info_widget = self.query_one("#info", Static)
        info_widget.update(f"⏳ Downloading: {filename}")

        progress = ProgressBar(total=100, show_eta=True)
        await self.mount(progress)

        try:

            def sync_download():

                with requests.get(url, stream=True) as r:
                    r.raise_for_status()

                    total = int(r.headers.get("content-length", 0))
                    downloaded = 0

                    with open(filename, "wb") as f:

                        for chunk in r.iter_content(chunk_size=16384):

                            if chunk:
                                f.write(chunk)
                                downloaded += len(chunk)

                                if total > 0:
                                    self.app.call_from_thread(
                                        progress.update,
                                        progress=int(downloaded / total * 100)
                                    )

            await asyncio.to_thread(sync_download)

            info_widget.update(f"✅ Finished: {filename}")

        except Exception as e:
            info_widget.update(f"❌ Error: {str(e)}")

        finally:
            await asyncio.sleep(2)
            await progress.remove()
            self.refresh_view()


if __name__ == "__main__":

    base_url = input("Masukkan BASE_URL: ").strip()

    if not base_url.endswith("/"):
        base_url += "/"

    FileBrowser(base_url).run()