import { h, icon, fmtBytes, fmtDate, fmtInt, pill, toast, confirmDialog, emptyState, clear, errorBanner } from "../dom.js";
import { api, isAbort } from "../api.js";
import { state, refreshRepos, selectRepo } from "../state.js";
import { navigate } from "../router.js";
import { pageHead } from "./common.js";

export async function mount(root, { signal }) {
  const maxMb = state.system ? "" : "";
  const errorHost = h("div");
  const progressHost = h("div");
  const fileInput = h("input", { type: "file", accept: ".zip,application/zip", class: "sr-only", id: "zip-input", tabindex: "-1" });
  const nameInput = h("input", { type: "text", placeholder: "Display name (optional)", maxlength: 100, "aria-label": "Repository display name" });
  const ghInput = h("input", { type: "url", placeholder: "https://github.com/owner/repo", "aria-label": "GitHub repository URL", style: "flex:1;min-width:240px" });
  const ghBtn = h("button", { class: "btn primary", type: "button" }, icon("link", 16), "Import from GitHub");
  const listHost = h("div");
  let busy = false;

  const showError = (err) => clear(errorHost).append(err ? errorBanner(err) : "");
  const setBusy = (v) => { busy = v; ghBtn.disabled = v; fileInput.disabled = v; };

  async function finish(repo) {
    await refreshRepos();
    selectRepo(repo.id);
    toast(`Imported ${repo.name}: ${repo.file_count} files.`, "success");
    clear(progressHost);
    setBusy(false);
  }

  async function uploadZip(file) {
    if (busy || !file) return;
    showError(null);
    if (!/\.zip$/i.test(file.name)) return showError(new Error("Please choose a .zip file."));
    setBusy(true);
    const bar = h("progress", { max: 100, value: 0, "aria-label": "Upload progress" });
    const text = h("span", { class: "small muted" }, `Uploading ${file.name}…`);
    clear(progressHost).append(h("div", { class: "stack" }, text, bar));
    const fd = new FormData();
    fd.append("file", file);
    if (nameInput.value.trim()) fd.append("name", nameInput.value.trim());
    try {
      const repo = await api.upload("/repositories", fd, {
        onProgress: (l, t) => (bar.value = Math.round((l / t) * 100)),
        onUploaded: () => { text.textContent = "Validating and extracting safely…"; bar.removeAttribute("value"); },
      });
      nameInput.value = "";
      await finish(repo);
      await load();
    } catch (err) {
      clear(progressHost);
      setBusy(false);
      showError(err);
    }
  }

  async function importGithub() {
    if (busy) return;
    showError(null);
    const url = ghInput.value.trim();
    if (!url) return showError(new Error("Enter a GitHub repository URL."));
    setBusy(true);
    clear(progressHost).append(h("div", { class: "stack" }, h("span", { class: "small muted" }, "Downloading the archive and validating it. This can take a minute…"), h("div", { class: "indeterminate" })));
    try {
      const repo = await api.post("/repositories", { github_url: url });
      ghInput.value = "";
      await finish(repo);
      await load();
    } catch (err) {
      clear(progressHost);
      setBusy(false);
      showError(err);
    }
  }

  ghBtn.addEventListener("click", importGithub);
  ghInput.addEventListener("keydown", (e) => e.key === "Enter" && importGithub());
  fileInput.addEventListener("change", () => { uploadZip(fileInput.files[0]); fileInput.value = ""; });

  const drop = h("div", { class: "dropzone", id: "dropzone" }, icon("upload", 30),
    h("strong", {}, "Drop a repository ZIP here"),
    h("span", { class: "small" }, "or"),
    h("label", { class: "btn", for: "zip-input", tabindex: "0", onKeydown: (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), fileInput.click()) }, "Choose ZIP file"),
    h("span", { class: "small" }, "The archive is checked for unsafe paths, links and zip bombs, then unpacked into app storage. It is never executed."));
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => uploadZip(e.dataTransfer.files[0]));

  async function load() {
    try {
      const { items } = await api.get("/repositories", { signal });
      clear(listHost).append(
        items.length
          ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Name"), h("th", {}, "Source"), h("th", { class: "num" }, "Files"), h("th", { class: "num" }, "Size"), h("th", {}, "Imported"), h("th", {}, "Latest scan"), h("th", {}, "Actions"))),
              h("tbody", {}, ...items.map((r) => h("tr", { class: r.id === state.repoId ? "selected" : "" },
                h("td", { class: "break" }, h("strong", {}, r.name), r.id === state.repoId ? h("span", { class: "muted small" }, "  (active)") : null),
                h("td", { class: "break" }, r.source, r.source_ref ? h("div", { class: "small muted" }, r.source_ref) : null),
                h("td", { class: "num" }, fmtInt(r.file_count)), h("td", { class: "num" }, fmtBytes(r.total_bytes)), h("td", {}, fmtDate(r.imported_at)),
                h("td", {}, r.latest_scan_id ? h("span", {}, fmtInt(r.latest_finding_count), " findings") : h("span", { class: "muted" }, "Not scanned")),
                h("td", {}, h("div", { class: "row" },
                  h("button", { class: "btn small", type: "button", disabled: r.id === state.repoId, onClick: () => selectRepo(r.id) }, "Select"),
                  h("button", { class: "btn small primary", type: "button", onClick: () => { selectRepo(r.id); navigate("scan"); } }, "Scan"),
                  h("button", { class: "btn small danger", type: "button", "aria-label": `Delete ${r.name}`, onClick: () => remove(r) }, icon("trash", 14), "Delete")))))))
          )
          : emptyState({ iconName: "folder", title: "No repositories yet", body: "Import one above to get started." }),
      );
    } catch (err) {
      if (!isAbort(err)) clear(listHost).append(errorBanner(err, load));
    }
  }

  async function remove(repo) {
    const ok = await confirmDialog({ title: `Delete ${repo.name}?`, body: "This removes the imported copy, its scans, findings, explanations, proposals and test suggestions from RepoGuardian. Your original files are not touched.", confirmLabel: "Delete repository", danger: true });
    if (!ok) return;
    try {
      await api.del(`/repositories/${repo.id}`);
      toast(`Deleted ${repo.name}.`, "success");
      await refreshRepos();
      await load();
    } catch (err) {
      showError(err);
    }
  }

  clear(root).append(
    pageHead("Repositories", "Import a Python repository from a ZIP file or a public GitHub URL. Only Python files are analysed."),
    errorHost,
    h("div", { class: "grid two" },
      h("section", { class: "card stack" }, h("h2", {}, "Upload a ZIP"), nameInput, drop, fileInput),
      h("section", { class: "card stack" }, h("h2", {}, "Import from GitHub"),
        h("p", { class: "muted small" }, "Public repositories only. RepoGuardian downloads the repository's ZIP archive from codeload.github.com (the network is used only for this download). Accepts https://github.com/owner/repo and /tree/<branch> links."),
        h("div", { class: "row" }, ghInput, ghBtn)),
    ),
    progressHost,
    h("section", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Imported repositories"), listHost),
  );
  await load();
}
