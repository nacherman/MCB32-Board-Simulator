"""
@file      project_actions.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Project loading and Keil .uvprojx XML parsing.

Mixin class providing project file handling for MCB32Simulator.
Parses uVision project XML: source files, include paths, defines, CPU info.

@dependencies
- os, xml.etree.ElementTree
- PyQt5 Base Modules
"""

import os
import xml.etree.ElementTree as ET

from PyQt5.QtWidgets import QFileDialog, QTreeWidgetItem


class ProjectActionsMixin:
    """Mixin providing project loading and .uvprojx parsing methods."""

    def _load_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Keil uVision Project", "",
            "uVision Project (*.uvprojx);;All Files (*)")
        if not path:
            return
        self._project_path = path
        self._project_dir = os.path.dirname(path)
        self._parse_uvprojx(path)

    def _parse_uvprojx(self, path):
        try:
            tree = ET.parse(path)
            root = tree.getroot()

            out_name = root.find('.//OutputName')
            proj_name = out_name.text if out_name is not None else os.path.basename(path)
            target_name = root.find('.//TargetName')

            proj_dir = os.path.dirname(path)
            type_map = {'1': 'C Source', '2': 'ASM', '3': 'Object',
                        '4': 'Library', '5': 'Text'}

            # Extract source files from <Groups>/<Group>/<Files>/<File>
            source_files = []
            seen_names = set()
            files = root.findall('.//File')
            for f in files:
                fname = f.find('FileName')
                ftype = f.find('FileType')
                fpath = f.find('FilePath')
                if fname is not None and fname.text not in seen_names:
                    seen_names.add(fname.text)
                    ft = ftype.text if ftype is not None else '?'
                    fp = fpath.text if fpath is not None else fname.text
                    source_files.append((fname.text, type_map.get(ft, ft), fp, ft))

            # Also scan RTE files section (<RTE><files><file>)
            rte_files = root.findall('.//RTE/files/file')
            for rf in rte_files:
                rname = rf.find('name')
                rcat = rf.find('category')
                rinst = rf.find('instance')
                if rname is not None and rinst is not None:
                    fname = os.path.basename(rinst.text)
                    if fname not in seen_names:
                        seen_names.add(fname)
                        cat = rcat.text if rcat is not None else ''
                        if cat == 'source' or fname.endswith('.c'):
                            ft_num = '1'
                        elif cat == 'sourceAsm' or fname.endswith('.s'):
                            ft_num = '2'
                        elif cat == 'library':
                            ft_num = '4'
                        elif cat == 'header':
                            continue  # Headers are found via include paths
                        else:
                            continue
                        fpath = rinst.text
                        source_files.append(
                            (fname, type_map.get(ft_num, cat), fpath, ft_num))

            # Scan RTE directory on disk for any missed files
            rte_dir = os.path.join(proj_dir, 'RTE')
            if os.path.isdir(rte_dir):
                for root_d, dirs, fnames in os.walk(rte_dir):
                    for fn in fnames:
                        if fn in seen_names:
                            continue
                        if fn.endswith('.c'):
                            rel_path = os.path.relpath(os.path.join(root_d, fn), proj_dir)
                            source_files.append((fn, 'C Source', rel_path, '1'))
                            seen_names.add(fn)
                        elif fn.endswith('.s') or fn.endswith('.S'):
                            rel_path = os.path.relpath(os.path.join(root_d, fn), proj_dir)
                            source_files.append((fn, 'ASM', rel_path, '2'))
                            seen_names.add(fn)

            # Extract include paths
            inc_path_elem = root.find('.//IncludePath')
            include_paths = []
            if inc_path_elem is not None and inc_path_elem.text:
                include_paths = [p.strip() for p in inc_path_elem.text.split(';') if p.strip()]

            # Extract defines
            define_elem = root.find('.//Define')
            defines = []
            if define_elem is not None and define_elem.text:
                defines = [d.strip() for d in define_elem.text.split(',') if d.strip()]

            # Extract CPU info
            cpu_elem = root.find('.//Cpu')
            cpu_info = cpu_elem.text if cpu_elem is not None else ""

            # Store parsed info
            self._parsed_project = {
                'name': proj_name,
                'target': target_name.text if target_name is not None else 'Target 1',
                'source_files': source_files,
                'include_paths': include_paths,
                'defines': defines,
                'cpu_info': cpu_info,
                'project_dir': os.path.dirname(path),
            }

            self.proj_name_label.setText(f"Project: {proj_name}")
            self.proj_target_label.setText(
                f"Target: {target_name.text if target_name is not None else 'Target 1'}")
            self.proj_status_label.setText("Status: Loaded")
            self.status_label.setText(f"Project: {proj_name}")

            self.source_tree.clear()
            for fname, ftype, fp, _ in source_files:
                self.source_tree.addTopLevelItem(QTreeWidgetItem([fname, ftype]))

            self.act_build.setEnabled(True)
            self._log(f"Project loaded: {proj_name}", "info", "System")
            self._log(f"Found {len(source_files)} source files", "info", "System")
            for fname, ftype, fp, _ in source_files:
                self._log(f"  {fname} ({ftype})", "", "System")
            if include_paths:
                self._log(f"Include paths: {'; '.join(include_paths)}", "info", "System")
            if defines:
                self._log(f"Defines: {', '.join(defines)}", "info", "System")
            self._log(f"CPU: {cpu_info[:80]}..." if len(cpu_info) > 80 else f"CPU: {cpu_info}",
                      "info", "System")
            self.side_panel.setCurrentIndex(2)

        except Exception as e:
            self._log(f"Error loading project: {e}", "error", "System")
