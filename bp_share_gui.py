#!/usr/bin/env python3
"""
ILLSpace Blueprint Share -- GUI
Run:  python  bp_share_gui.py     (Windows: double-click, or `py bp_share_gui.py`)
Keep bp_core.py in the same folder.

CLOSE THE GAME before merging (the game rewrites Blueprints.sav on exit).
Typical Blueprints.sav location:
  C:\\Users\\<you>\\AppData\\Local\\ILLSpace\\Saved\\SaveGames\\Blueprints.sav
"""
import os, sys, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    import bp_core
except Exception as e:
    raise SystemExit("bp_core.py must be in the same folder as this GUI.\n"+str(e))

DEFAULT_HINT = os.path.expandvars(r"%LOCALAPPDATA%\ILLSpace\Saved\SaveGames")

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ILLSpace Blueprint Share")
        self.geometry("900x560")
        self.minsize(720, 480)
        self.bp_path = tk.StringVar()
        self._reorder_bak_path = None   # which file we've already .bak'd this session (limits reorder backups)
        self._build()

    def _build(self):
        pad=dict(padx=8, pady=6)
        # --- file row ---
        top=ttk.LabelFrame(self, text="Your Blueprints.sav")
        top.pack(fill="x", **pad)
        row=ttk.Frame(top); row.pack(fill="x", padx=8, pady=8)
        ttk.Entry(row, textvariable=self.bp_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self.browse_bp).pack(side="left", padx=(6,0))
        ttk.Button(row, text="Reload list", command=self.refresh).pack(side="left", padx=(6,0))

        # --- list of blueprints ---
        mid=ttk.LabelFrame(self, text="Blueprints in this file")
        mid.pack(fill="both", expand=True, **pad)
        cols=("idx","name","size")
        self.tree=ttk.Treeview(mid, columns=cols, show="headings", height=10)
        for c,w,t in (("idx",50,"#"),("name",360,"Name"),("size",140,"Size (bytes)")):
            self.tree.heading(c, text=t); self.tree.column(c, width=w, anchor=("center" if c!="name" else "w"))
        self.tree.pack(side="left", fill="both", expand=True, padx=(8,0), pady=8)
        sb=ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview); sb.pack(side="left", fill="y", pady=8)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda e: self.rename_selected())

        # --- actions ---
        act=ttk.Frame(self); act.pack(fill="x", **pad)
        ttk.Button(act, text="Export selected →  share file", command=self.export_selected).pack(side="left")
        ttk.Button(act, text="Merge a shared file  →  this list", command=self.merge_file).pack(side="left", padx=(8,0))
        ttk.Button(act, text="Rename", command=self.rename_selected).pack(side="left", padx=(8,0))
        ttk.Button(act, text="Move \u25b2", command=lambda: self.move_selected(-1)).pack(side="left", padx=(8,0))
        ttk.Button(act, text="Move \u25bc", command=lambda: self.move_selected(+1)).pack(side="left", padx=(2,0))
        ttk.Button(act, text="Delete selected", command=self.delete_selected).pack(side="right")
        ttk.Button(act, text="Fix hidden", command=self.fix_hidden).pack(side="right", padx=(0,8))

        # --- status ---
        self.status=tk.StringVar(value="Pick your Blueprints.sav to begin.  Double-click a row to rename.  Close the game before editing.")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w").pack(fill="x", side="bottom")

    def browse_bp(self):
        init = DEFAULT_HINT if os.path.isdir(DEFAULT_HINT) else os.path.expanduser("~")
        p=filedialog.askopenfilename(title="Select Blueprints.sav", initialdir=init,
                                     filetypes=[("Save files","*.sav"),("All files","*.*")])
        if p: self.bp_path.set(p); self._reorder_bak_path=None; self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        p=self.bp_path.get().strip()
        if not p: return
        if not os.path.isfile(p):
            self.status.set("File not found."); return
        try:
            rows=bp_core.list_blueprints(p)
            for idx,name,size in rows:
                self.tree.insert("", "end", values=(idx,name,f"{size:,}"))
            self.status.set(f"Loaded {len(rows)} blueprint(s).")
        except Exception as e:
            self.status.set("Could not read file: "+str(e))
            messagebox.showerror("Read error", f"Could not parse this file:\n\n{e}")

    def _selected_index0(self):
        sel=self.tree.selection()
        if not sel: return None
        vals=self.tree.item(sel[0],"values")
        return int(vals[0])-1, vals[1]

    def _reselect_index0(self, i0):
        kids=self.tree.get_children()
        if 0<=i0<len(kids):
            iid=kids[i0]
            self.tree.selection_set(iid); self.tree.focus(iid); self.tree.see(iid)

    def rename_selected(self):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        s=self._selected_index0()
        if s is None: messagebox.showinfo("Pick one","Select a blueprint in the list to rename."); return
        i0,name=s
        new=simpledialog.askstring("Rename blueprint","New name:",initialvalue=name,parent=self)
        if new is None: return
        new=new.strip()
        if not new: messagebox.showwarning("Empty name","The name cannot be empty."); return
        if new==name: return
        try:
            existing=[n for _,n,_ in bp_core.list_blueprints(p)]
        except Exception:
            existing=[]
        if new in existing and not messagebox.askyesno("Duplicate name",
                f"You already have a blueprint called '{new}'.\nUse this name anyway?"):
            return
        if not messagebox.askyesno("Confirm rename",
                f"Rename '{name}'  ->  '{new}' ?\n\n"
                f"A backup (.bak) will be made first.\nMake sure the GAME IS CLOSED."):
            return
        try:
            nm,cnt,bak=bp_core.rename_one(p,i0,new,make_backup=True)
            self.refresh()
            self._reselect_index0(i0)
            self.status.set(f"Renamed to '{nm}'. Backup: {os.path.basename(bak)}")
        except Exception as e:
            messagebox.showerror("Rename failed", f"{e}\n\nYour file was NOT changed.")

    def move_selected(self, direction):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        s=self._selected_index0()
        if s is None: messagebox.showinfo("Pick one","Select a blueprint in the list to move."); return
        i0,name=s
        n=len(self.tree.get_children())
        j=i0+direction
        if j<0 or j>=n: return  # already at an edge; nothing to do
        # Back up once per loaded file: repeated moves on a multi-MB save shouldn't pile up copies.
        mk = (self._reorder_bak_path != p)
        try:
            names,bak=bp_core.move_blueprint(p,i0,direction,make_backup=mk)
            if bak: self._reorder_bak_path=p
            self.refresh()
            self._reselect_index0(j)
            tail=f"  Backup: {os.path.basename(bak)}" if bak else ""
            self.status.set(f"Moved '{name}' {'up' if direction<0 else 'down'}.{tail}")
        except Exception as e:
            messagebox.showerror("Move failed", f"{e}\n\nYour file was NOT changed.")

    def export_selected(self):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        s=self._selected_index0()
        if s is None: messagebox.showinfo("Pick one","Select a blueprint in the list to export."); return
        i0,name=s
        safe="".join(c for c in name if c.isalnum() or c in "_-") or "blueprint"
        out=filedialog.asksaveasfilename(title="Save shareable blueprint as…",
                initialfile=f"{safe}.bpshare.sav", defaultextension=".sav",
                filetypes=[("Blueprint share","*.sav"),("All files","*.*")])
        if not out: return
        try:
            nm,sz=bp_core.export_one(p,i0,out)
            self.status.set(f"Exported '{nm}'  ->  {os.path.basename(out)}  ({sz:,} bytes)")
            messagebox.showinfo("Exported", f"Exported '{nm}' to:\n{out}\n\nSend this file to a friend; they use Merge to add it.")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))

    def merge_file(self):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        inc=filedialog.askopenfilename(title="Select a shared blueprint file (.bpshare.sav)",
                filetypes=[("Blueprint share","*.sav"),("All files","*.*")])
        if not inc: return
        try:
            incoming=bp_core.list_blueprints(inc)
            if not incoming: messagebox.showerror("Empty","That file has no blueprint in it."); return
            inname=incoming[0][1]
        except Exception as e:
            messagebox.showerror("Bad file", f"Couldn't read that shared file:\n{e}"); return
        warn=""
        if bp_core.dup_name(p, inname):
            warn=f"\n\nYou already have '{inname}'. It will be added as a numbered copy, e.g. '{inname} (2)'."
        if not messagebox.askyesno("Confirm merge",
                f"Add blueprint '{inname}' to:\n{os.path.basename(p)} ?\n\n"
                f"A backup (.bak) will be made first.\nMake sure the GAME IS CLOSED.{warn}"):
            return
        try:
            nm,cnt,bak,renamed_from=bp_core.merge_one_v2(p,inc,make_backup=True,auto_suffix=True)
            self.refresh()
            note=f" (renamed from '{renamed_from}' to avoid a duplicate)" if renamed_from else ""
            self.status.set(f"Merged '{nm}'{note}. Now {cnt} blueprints. Backup: {os.path.basename(bak)}")
            messagebox.showinfo("Merged",
                f"Added '{nm}'{note}.\nYou now have {cnt} blueprints.\n\n"
                f"Backup saved as:\n{bak}\n\nStart the game and check your build menu.")
        except Exception as e:
            messagebox.showerror("Merge failed", f"{e}\n\nYour file was NOT changed.")


    def delete_selected(self):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        s=self._selected_index0()
        if s is None: messagebox.showinfo("Pick one","Select a blueprint in the list to delete."); return
        i0,name=s
        if not messagebox.askyesno("Confirm delete",
                f"Permanently remove blueprint '{name}' from:\n{os.path.basename(p)} ?\n\n"
                f"A backup (.bak) will be made first.\nMake sure the GAME IS CLOSED."):
            return
        try:
            nm,cnt,bak=bp_core.delete_one(p,i0,make_backup=True)
            self.refresh()
            self.status.set(f"Deleted '{nm}'. Now {cnt} blueprints. Backup: {os.path.basename(bak)}")
            messagebox.showinfo("Deleted",
                f"Removed '{nm}'. You now have {cnt} blueprints.\n\n"
                f"Backup saved as:\n{bak}\n\nStart the game to confirm.")
        except Exception as e:
            messagebox.showerror("Delete failed", f"{e}\n\nYour file was NOT changed.")

    def fix_hidden(self):
        p=self.bp_path.get().strip()
        if not os.path.isfile(p): messagebox.showwarning("No file","Pick your Blueprints.sav first."); return
        try:
            temps=bp_core.find_temp_id_blueprints(p)
        except Exception as e:
            messagebox.showerror("Read error", str(e)); return
        if not temps:
            self.status.set("No hidden (temp-ID) blueprints found.")
            messagebox.showinfo("Nothing to fix",
                "No hidden blueprints found.\n\nEvery blueprint already has a proper ID.")
            return
        listing="\n".join(f"   #{i+1}  {nm}" for i,nm in temps)
        if not messagebox.askyesno("Fix hidden blueprints",
                "These blueprints have a placeholder ID and won't show in the game's build menu:\n\n"
                f"{listing}\n\n"
                "Give each a proper unique ID so the game shows them?\n\n"
                "A backup (.bak) will be made first.\nMake sure the GAME IS CLOSED."):
            return
        try:
            changes,bak=bp_core.fix_temp_station_ids(p,make_backup=True)
            self.refresh()
            fixed=", ".join(f"'{nm}'" for _,nm,_,_ in changes)
            self.status.set(f"Fixed {len(changes)} blueprint(s): {fixed}. Backup: {os.path.basename(bak)}")
            messagebox.showinfo("Fixed",
                f"Gave a proper ID to {len(changes)} blueprint(s):\n{fixed}\n\n"
                f"Backup saved as:\n{bak}\n\nStart the game -- they should now appear in the build menu.")
        except Exception as e:
            messagebox.showerror("Fix failed", f"{e}\n\nYour file was NOT changed.")

if __name__=="__main__":
    try:
        App().mainloop()
    except Exception:
        traceback.print_exc()
        input("Error (press Enter to close)…")