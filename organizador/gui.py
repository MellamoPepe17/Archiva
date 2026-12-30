"""Interfaz gráfica clásica con Tkinter (biblioteca estándar), en español.

Respaldo sin PySide6: sin arrastrar-y-soltar ni animaciones, pero con la
misma funcionalidad, incluida la opción de copiar o mover.
"""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .service import analyze, organize, summary


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Archiva")
        self.geometry("900x620")
        self.minsize(760, 520)
        self.search_folders: list[str] = []
        self._build_widgets()

    def _build_widgets(self) -> None:
        pad = {"padx": 10, "pady": 6}
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, **pad)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Proyecto (.drp, .prproj, .aep, .aepx):").grid(
            row=0, column=0, sticky="w", **pad)
        self.project_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.project_var).grid(
            row=0, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="Elegir…", command=self._choose_project).grid(
            row=0, column=2, **pad)

        ttk.Label(frame, text="Buscar faltantes en:").grid(
            row=1, column=0, sticky="nw", **pad)
        self.folders_box = tk.Listbox(frame, height=3)
        self.folders_box.grid(row=1, column=1, sticky="ew", **pad)
        folder_buttons = ttk.Frame(frame)
        folder_buttons.grid(row=1, column=2, sticky="n", **pad)
        ttk.Button(folder_buttons, text="Añadir carpeta…",
                   command=self._add_folder).pack(fill="x")
        ttk.Button(folder_buttons, text="Quitar seleccionada",
                   command=self._remove_folder).pack(fill="x", pady=(4, 0))

        ttk.Label(frame, text="Carpeta destino:").grid(
            row=2, column=0, sticky="w", **pad)
        self.dest_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.dest_var).grid(
            row=2, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="Elegir…", command=self._choose_dest).grid(
            row=2, column=2, **pad)

        actions = ttk.Frame(frame)
        actions.grid(row=3, column=0, columnspan=3, sticky="w", **pad)
        ttk.Button(actions, text="1. Analizar / vista previa",
                   command=self._preview).pack(side="left")
        self.mode_var = tk.StringVar(value="copy")
        ttk.Radiobutton(actions, text="Copiar", value="copy",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side="left", padx=(14, 0))
        ttk.Radiobutton(actions, text="Mover", value="move",
                        variable=self.mode_var,
                        command=self._on_mode_change).pack(side="left")
        self.organize_button = ttk.Button(
            actions, text="2. Organizar (copiar)", command=self._organize)
        self.organize_button.pack(side="left", padx=(10, 0))

        columns = ("estado", "categoria", "archivo", "detalle")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings")
        for col, title, width in [
                ("estado", "Estado", 110), ("categoria", "Categoría", 110),
                ("archivo", "Archivo", 220), ("detalle", "Ruta / destino", 420)]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width)
        self.tree.grid(row=4, column=0, columnspan=3, sticky="nsew", **pad)
        frame.rowconfigure(4, weight=1)

        self.status_var = tk.StringVar(
            value="Elige un proyecto y pulsa «Analizar». En modo Copiar tus "
                  "originales quedan intactos; en modo Mover se trasladan "
                  "con confirmación y deshacer.")
        ttk.Label(frame, textvariable=self.status_var, wraplength=860).grid(
            row=5, column=0, columnspan=3, sticky="w", **pad)

    # --- selectores -----------------------------------------------------
    def _choose_project(self) -> None:
        path = filedialog.askopenfilename(
            title="Elige el archivo de proyecto",
            filetypes=[("Proyectos de edición", "*.drp *.prproj *.aep *.aepx"),
                       ("Todos los archivos", "*.*")])
        if path:
            self.project_var.set(path)

    def _add_folder(self) -> None:
        path = filedialog.askdirectory(title="Carpeta donde buscar faltantes")
        if path and path not in self.search_folders:
            self.search_folders.append(path)
            self.folders_box.insert("end", path)

    def _remove_folder(self) -> None:
        selection = self.folders_box.curselection()
        if selection:
            index = selection[0]
            self.folders_box.delete(index)
            del self.search_folders[index]

    def _choose_dest(self) -> None:
        path = filedialog.askdirectory(title="Carpeta destino")
        if path:
            self.dest_var.set(path)

    def _on_mode_change(self) -> None:
        mover = self.mode_var.get() == "move"
        self.organize_button.config(
            text="2. Organizar (mover)" if mover else "2. Organizar (copiar)")

    # --- acciones -------------------------------------------------------
    def _validated_project(self) -> str | None:
        project = self.project_var.get().strip()
        if not project or not Path(project).is_file():
            messagebox.showwarning("Falta el proyecto",
                                   "Elige primero un archivo de proyecto válido.")
            return None
        return project

    def _run_async(self, work, done) -> None:
        self.status_var.set("Trabajando…")

        def runner():
            try:
                result = work()
            except Exception as error:  # se muestra al usuario, no se traga
                self.after(0, lambda: messagebox.showerror("Error", str(error)))
                self.after(0, lambda: self.status_var.set("Hubo un error."))
                return
            self.after(0, lambda: done(result))

        threading.Thread(target=runner, daemon=True).start()

    def _show_assets(self, assets) -> None:
        self.tree.delete(*self.tree.get_children())
        for asset in assets:
            detail = asset.found_path or asset.original_path
            if asset.candidates:
                detail = "Ambiguo: " + " | ".join(asset.candidates)
            self.tree.insert("", "end", values=(
                asset.status, asset.category, asset.name, detail))

    def _preview(self) -> None:
        project = self._validated_project()
        if not project:
            return
        folders = list(self.search_folders)

        def done(assets):
            self._show_assets(assets)
            info = summary(assets)
            self.status_var.set(
                f"Vista previa: {info['total']} archivos {info['por_estado']}. "
                "Si todo se ve bien, elige destino y pulsa «Organizar».")

        self._run_async(lambda: analyze(project, folders), done)

    def _organize(self) -> None:
        project = self._validated_project()
        if not project:
            return
        dest = self.dest_var.get().strip()
        if not dest:
            messagebox.showwarning("Falta el destino",
                                   "Elige la carpeta destino primero.")
            return
        mode = self.mode_var.get()
        if mode == "move":
            confirmation = (
                "Se MOVERÁN los archivos localizados a la carpeta destino "
                "con la estructura organizada.\n\n⚠️ Los originales SALDRÁN "
                "de su ubicación actual y quedarán solo en la estructura "
                "organizada. Podrás deshacerlo con el manifest.\n\n"
                "¿Seguro que quieres MOVER (no copiar)?")
        else:
            confirmation = (
                "Se COPIARÁN los archivos localizados a la carpeta destino "
                "con la estructura organizada.\n\nTus archivos originales "
                "quedan intactos. ¿Continuar?")
        if not messagebox.askyesno("Confirmar organización", confirmation):
            return
        folders = list(self.search_folders)

        def done(result):
            self.tree.delete(*self.tree.get_children())
            for item in result["plan"]["archivos"]:
                self.tree.insert("", "end", values=(
                    item["status"], item["category"], item["name"],
                    item["destination"]))
            message = f"Listo. Manifest: {result.get('manifest', '')}"
            if result.get("proyecto_destino"):
                tipo = ("reenlazado" if result.get("proyecto_tipo") == "reenlazado"
                        else "copia exacta")
                message += (f"\nProyecto en la carpeta nueva ({tipo}, único, "
                            f"con su nombre original): "
                            f"{result['proyecto_destino']}")
            if result.get("nota_reenlace"):
                message += f"\n{result['nota_reenlace']}"
            self.status_var.set(message)
            messagebox.showinfo("Organización terminada", message)

        self._run_async(
            lambda: organize(project, dest, folders, apply=True, mode=mode),
            done)


def main() -> int:
    App().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
