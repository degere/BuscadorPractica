#!/usr/bin/env python3
"""Ventana para configurar y ejecutar el buscador de prácticas."""
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import buscador_practicas as core


class App:
    def __init__(self, root):
        self.root = root
        root.title("Buscador de prácticas")
        root.geometry("900x700")
        root.minsize(760, 600)
        self.cfg = core.cargar_config()
        self.sec = core.cargar_secretos()
        self.urls = {}          # id de fila -> enlace
        self.timer = None
        self.ocupado = False
        self._construir()
        self._programar_auto()

    # ------------------------------------------------------------ interfaz
    def _construir(self):
        c, r = self.cfg, self.root
        pad = {"padx": 8, "pady": 4}
        marco = ttk.Frame(r, padding=10)
        marco.pack(fill="both", expand=True)

        # --- qué busco
        f1 = ttk.LabelFrame(marco, text="Qué busco", padding=8)
        f1.pack(fill="x")
        ttk.Label(f1, text="Carrera / área:").grid(row=0, column=0, sticky="w", **pad)
        self.v_carrera = tk.StringVar(value=c["carrera"])
        cb = ttk.Combobox(f1, textvariable=self.v_carrera, values=list(core.PRESETS),
                          state="readonly", width=36)
        cb.grid(row=0, column=1, sticky="w", **pad)
        cb.bind("<<ComboboxSelected>>", self._cambio_carrera)
        ttk.Label(f1, text="Palabras del cargo\n(separadas por coma):").grid(row=1, column=0, sticky="nw", **pad)
        self.t_palabras = tk.Text(f1, height=3, width=70, wrap="word")
        self.t_palabras.grid(row=1, column=1, columnspan=3, sticky="ew", **pad)
        self.t_palabras.insert("1.0", ", ".join(c["palabras_rol"]))
        self.v_practica = tk.BooleanVar(value=c["tipo_practica"])
        self.v_junior = tk.BooleanVar(value=c["tipo_junior"])
        ttk.Checkbutton(f1, text="Prácticas / pasantías", variable=self.v_practica).grid(row=2, column=1, sticky="w", **pad)
        ttk.Checkbutton(f1, text="Junior / sin experiencia", variable=self.v_junior).grid(row=2, column=2, sticky="w", **pad)
        ttk.Label(f1, text="Ubicación contiene\n(ej: Los Lagos, Santiago):").grid(row=3, column=0, sticky="nw", **pad)
        self.v_ubic = tk.StringVar(value=c["ubicacion"])
        ttk.Entry(f1, textvariable=self.v_ubic, width=38).grid(row=3, column=1, sticky="w", **pad)
        self.v_remoto = tk.BooleanVar(value=c["incluir_remoto"])
        ttk.Checkbutton(f1, text="Incluir remotos", variable=self.v_remoto).grid(row=3, column=2, sticky="w", **pad)
        self.v_ingles = tk.BooleanVar(value=c.get("incluir_ingles", True))
        ttk.Checkbutton(f1, text="Incluir avisos en inglés", variable=self.v_ingles).grid(row=3, column=3, sticky="w", **pad)
        f1.columnconfigure(1, weight=1)

        # --- dónde busco
        f2 = ttk.LabelFrame(marco, text="Dónde busco", padding=8)
        f2.pack(fill="x", pady=6)
        self.v_fuentes = {}
        nombres = {"chiletrabajos": "Chiletrabajos", "firstjob": "FirstJob", "getonboard": "Get on Board", "jooble": "Jooble", "computrabajo": "Computrabajo", "chiletrabajos_practicas": "Chiletrabajos prácticas", "remotive": "Remotive", "remoteok": "RemoteOK", "weworkremotely": "We Work Remotely", "himalayas": "Himalayas", "jobicy": "Jobicy", "workingnomads": "Working Nomads", "linkedin": "LinkedIn"}
        for i, (k, n) in enumerate(nombres.items()):
            self.v_fuentes[k] = tk.BooleanVar(value=c["fuentes"].get(k, True))
            ttk.Checkbutton(f2, text=n, variable=self.v_fuentes[k]).grid(row=0, column=i, sticky="w", **pad)
        ttk.Label(f2, text="Páginas de FirstJob:").grid(row=0, column=3, sticky="e", **pad)
        self.v_pag = tk.IntVar(value=c["firstjob_paginas"])
        ttk.Spinbox(f2, from_=1, to=10, textvariable=self.v_pag, width=4).grid(row=0, column=4, **pad)

        # --- correo
        f3 = ttk.LabelFrame(marco, text="Correo (Gmail)", padding=8)
        f3.pack(fill="x")
        ttk.Label(f3, text="Tu Gmail (remitente):").grid(row=0, column=0, sticky="w", **pad)
        self.v_user = tk.StringVar(value=self.sec["smtp_user"])
        ttk.Entry(f3, textvariable=self.v_user, width=32).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(f3, text="Contraseña de aplicación:").grid(row=0, column=2, sticky="e", **pad)
        self.v_clave = tk.StringVar(value=self.sec["smtp_password"])
        ttk.Entry(f3, textvariable=self.v_clave, show="•", width=22).grid(row=0, column=3, sticky="w", **pad)
        ttk.Label(f3, text="Enviar avisos a:").grid(row=1, column=0, sticky="w", **pad)
        self.v_dest = tk.StringVar(value=c["correo_destino"])
        ttk.Entry(f3, textvariable=self.v_dest, width=32).grid(row=1, column=1, sticky="w", **pad)
        self.v_envauto = tk.BooleanVar(value=c["enviar_auto"])
        ttk.Checkbutton(f3, text="Enviar por correo lo nuevo al buscar", variable=self.v_envauto).grid(row=1, column=2, columnspan=2, sticky="w", **pad)
        ttk.Label(f3, text="Buscar solo cada (horas, 0 = no):").grid(row=2, column=0, sticky="w", **pad)
        self.v_horas = tk.DoubleVar(value=c["auto_horas"])
        ttk.Spinbox(f3, from_=0, to=48, increment=1, textvariable=self.v_horas, width=6).grid(row=2, column=1, sticky="w", **pad)
        ttk.Button(f3, text="Enviar correo de prueba", command=self.prueba).grid(row=2, column=2, columnspan=2, sticky="w", **pad)

        # --- botones
        fb = ttk.Frame(marco)
        fb.pack(fill="x", pady=6)
        self.b_buscar = ttk.Button(fb, text="Buscar ahora", command=self.buscar)
        self.b_buscar.pack(side="left", padx=4)
        ttk.Button(fb, text="Guardar ajustes", command=self.guardar).pack(side="left", padx=4)
        ttk.Button(fb, text="Abrir aviso seleccionado", command=self.abrir).pack(side="left", padx=4)
        self.estado = tk.StringVar(value="Listo.")
        ttk.Label(fb, textvariable=self.estado).pack(side="right", padx=4)

        # --- resultados
        fr = ttk.Frame(marco)
        fr.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(fr, columns=("nuevo", "fuente", "titulo"), show="headings", height=10)
        self.tree.heading("nuevo", text="Nuevo")
        self.tree.heading("fuente", text="Fuente")
        self.tree.heading("titulo", text="Aviso (doble clic para abrir)")
        self.tree.column("nuevo", width=60, anchor="center", stretch=False)
        self.tree.column("fuente", width=110, stretch=False)
        self.tree.column("titulo", width=600)
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.abrir())
        self.tree.bind("<Return>", lambda e: self.abrir())

    # --------------------------------------------------------------- lógica
    def _cambio_carrera(self, _evt=None):
        palabras = core.PRESETS.get(self.v_carrera.get(), [])
        if palabras:
            self.t_palabras.delete("1.0", "end")
            self.t_palabras.insert("1.0", ", ".join(palabras))

    def _leer(self):
        palabras = [p.strip() for p in self.t_palabras.get("1.0", "end").replace("\n", ",").split(",") if p.strip()]
        try:
            pag = max(1, min(10, int(self.v_pag.get())))
        except (tk.TclError, ValueError):
            pag = 4
        try:
            horas = max(0.0, float(self.v_horas.get()))
        except (tk.TclError, ValueError):
            horas = 0.0
        self.cfg = {
            "carrera": self.v_carrera.get(), "palabras_rol": palabras,
            "tipo_practica": self.v_practica.get(), "tipo_junior": self.v_junior.get(),
            "ubicacion": self.v_ubic.get().strip(), "incluir_remoto": self.v_remoto.get(), "incluir_ingles": self.v_ingles.get(),
            "fuentes": {k: v.get() for k, v in self.v_fuentes.items()},
            "firstjob_paginas": pag, "correo_destino": self.v_dest.get().strip(),
            "enviar_auto": self.v_envauto.get(), "auto_horas": horas,
        }
        self.sec = {"smtp_user": self.v_user.get().strip(), "smtp_password": self.v_clave.get().strip()}
        return self.cfg

    def guardar(self, silencioso=False):
        cfg = self._leer()
        core.guardar_config(cfg)
        core.guardar_secretos(self.sec["smtp_user"], self.sec["smtp_password"])
        self._programar_auto()
        if not silencioso:
            self.estado.set("Ajustes guardados.")

    def _creds(self):
        return self.sec["smtp_user"], self.sec["smtp_password"], (self.cfg["correo_destino"] or self.sec["smtp_user"])

    def buscar(self):
        if self.ocupado:
            return
        self.guardar(silencioso=True)
        self.ocupado = True
        self.b_buscar.state(["disabled"])
        self.estado.set("Buscando…")
        threading.Thread(target=self._trabajo, daemon=True).start()

    def _trabajo(self):
        cfg = dict(self.cfg)
        user, clave, destino = self._creds()
        avisos, errores = core.buscar(cfg)
        vistos = core.cargar_vistos()
        nuevos_urls = {core.clave(a) for a in avisos if core.clave(a) not in vistos}
        msg_correo = ""
        if cfg["enviar_auto"] and nuevos_urls and user and clave:
            try:
                core.enviar([a for a in avisos if core.clave(a) in nuevos_urls], user, clave, destino)
                core.guardar_vistos(vistos | nuevos_urls)
                msg_correo = f" Correo enviado ({len(nuevos_urls)} nuevos)."
            except Exception as e:
                msg_correo = f" No se pudo enviar el correo: {e}"
        self.root.after(0, self._mostrar, avisos, nuevos_urls, errores, msg_correo)

    def _mostrar(self, avisos, nuevos_urls, errores, msg_correo):
        self.tree.delete(*self.tree.get_children())
        self.urls.clear()
        for a in sorted(avisos, key=lambda x: core.clave(x) not in nuevos_urls):
            iid = self.tree.insert("", "end", values=("●" if core.clave(a) in nuevos_urls else "", a["fuente"], a["titulo"]))
            self.urls[iid] = a["url"]
        txt = f"{len(avisos)} avisos, {len(nuevos_urls)} nuevos.{msg_correo}"
        if errores:
            txt += f" Fuentes con error: {len(errores)}."
            messagebox.showwarning("Algunas fuentes fallaron", "\n".join(errores))
        self.estado.set(txt)
        self.ocupado = False
        self.b_buscar.state(["!disabled"])

    def abrir(self):
        for iid in self.tree.selection():
            if iid in self.urls:
                webbrowser.open(self.urls[iid])

    def prueba(self):
        self._leer()
        user, clave, destino = self._creds()
        if not (user and clave):
            messagebox.showinfo("Falta información", "Escribe tu Gmail y la contraseña de aplicación.")
            return
        try:
            core.enviar([{"fuente": "Prueba", "titulo": "Si ves este correo, todo funciona",
                          "url": "https://firstjob.me/ofertas"}], user, clave, destino,
                        asunto="Prueba del buscador de prácticas")
            messagebox.showinfo("Listo", f"Correo de prueba enviado a {destino}.")
        except Exception as e:
            messagebox.showerror("No se pudo enviar", str(e))

    def _programar_auto(self):
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        horas = self.cfg.get("auto_horas", 0)
        if horas and horas > 0:
            self.timer = self.root.after(int(horas * 3600 * 1000), self._tick)

    def _tick(self):
        self.timer = None
        self.buscar()
        self._programar_auto()


if __name__ == "__main__":
    ventana = tk.Tk()
    App(ventana)
    ventana.mainloop()
