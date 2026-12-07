import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

import build


class TestBuildScript(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_parse_package_metadata(self):
        metadata = build.parse_package_metadata(PROJECT_ROOT)
        self.assertEqual(metadata["name"], "FreeCADT_TNuts_Workbench")
        self.assertEqual(metadata["version"], "1.0.0")

    def test_02_should_exclude(self):
        self.assertTrue(build.should_exclude(Path(".git/config")))
        self.assertTrue(build.should_exclude(Path("some/dir/__pycache__/mod.cpython-310.pyc")))
        self.assertTrue(build.should_exclude(Path("tests/test_feature.py")))
        self.assertTrue(build.should_exclude(Path("FreeCADT_TNuts_Workbench.iml")))
        self.assertTrue(build.should_exclude(Path("file.pyc")))

        self.assertFalse(build.should_exclude(Path("Init.py")))
        self.assertFalse(build.should_exclude(Path("InitGui.py")))
        self.assertFalse(build.should_exclude(Path("resources/icons/StlBackGrid.svg")))

    def test_03_copy_mod_files(self):
        target = self.temp_path / "mod_output"
        build.copy_mod_files(PROJECT_ROOT, target, build.DEFAULT_INCLUDES)

        self.assertTrue((target / "Init.py").is_file())
        self.assertTrue((target / "InitGui.py").is_file())
        self.assertTrue((target / "package.xml").is_file())
        self.assertFalse((target / "freecad" / "__init__.py").exists())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "__init__.py").is_file())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "models.py").is_file())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "core" / "utils.py").is_file())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "feature" / "back_grid.py").is_file())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "gui" / "task_panel.py").is_file())
        self.assertTrue((target / "freecad" / "tnuts_workbench" / "gui" / "command.py").is_file())
        self.assertTrue((target / "resources" / "icons" / "StlBackGrid.svg").is_file())
        self.assertTrue((target / "README.md").is_file())

        # Excluded items should not exist
        self.assertFalse((target / "tests").exists())
        self.assertFalse((target / "FreeCADT_TNuts_Workbench.iml").exists())

    def test_04_create_zip_archive(self):
        mod_dir = self.temp_path / "MyMod"
        mod_dir.mkdir()
        (mod_dir / "Init.py").write_text("# mod init")
        (mod_dir / "sub").mkdir()
        (mod_dir / "sub" / "asset.txt").write_text("hello asset")

        zip_dest = self.temp_path / "MyMod.zip"
        build.create_zip_archive(mod_dir, zip_dest)

        self.assertTrue(zip_dest.is_file())
        with zipfile.ZipFile(zip_dest, "r") as zf:
            namelist = zf.namelist()
            self.assertIn("MyMod/Init.py", namelist)
            self.assertIn("MyMod/sub/asset.txt", namelist)

    def test_05_copy_to_freecad_and_symlink(self):
        mod_source = self.temp_path / "FreeCADT_TNuts_Workbench"
        mod_source.mkdir()
        (mod_source / "Init.py").write_text("# test init")

        fc_mod_dir = self.temp_path / "FreeCAD_User" / "Mod"
        
        # Test copy
        build.copy_to_freecad(
            mod_source_dir=mod_source,
            mod_name="FreeCADT_TNuts_Workbench",
            target_mod_dir=fc_mod_dir,
            use_symlink=False,
            clean=True,
        )
        installed = fc_mod_dir / "FreeCADT_TNuts_Workbench"
        self.assertTrue(installed.is_dir())
        self.assertFalse(installed.is_symlink())
        self.assertTrue((installed / "Init.py").is_file())

        # Test symlink
        build.copy_to_freecad(
            mod_source_dir=mod_source,
            mod_name="FreeCADT_TNuts_Workbench",
            target_mod_dir=fc_mod_dir,
            use_symlink=True,
            clean=True,
        )
        self.assertTrue(installed.is_symlink())
        self.assertEqual(installed.resolve(), mod_source.resolve())

    def test_06_build_mod_and_cli(self):
        custom_dist = self.temp_path / "dist"
        custom_fc_mod = self.temp_path / "fc_mod"

        ret = build.build_mod(
            root_dir=PROJECT_ROOT,
            out_dir=custom_dist,
            create_zip=True,
            copy_freecad=True,
            freecad_mod_dir=str(custom_fc_mod),
            clean=True,
        )
        self.assertEqual(ret, 0)

        # Check packaged mod
        packaged = custom_dist / "FreeCADT_TNuts_Workbench"
        self.assertTrue(packaged.is_dir())
        self.assertTrue((packaged / "InitGui.py").is_file())
        self.assertTrue((packaged / "package.xml").is_file())

        # Check zip archive
        self.assertTrue((custom_dist / "FreeCADT_TNuts_Workbench.zip").is_file())
        self.assertTrue((custom_dist / "FreeCADT_TNuts_Workbench-v1.0.0.zip").is_file())

        # Check installed mod in target FreeCAD directory
        installed = custom_fc_mod / "FreeCADT_TNuts_Workbench"
        self.assertTrue(installed.is_dir())
        self.assertTrue((installed / "Init.py").is_file())
        self.assertTrue((installed / "InitGui.py").is_file())

    def test_07_cli_execution(self):
        custom_dist = self.temp_path / "cli_dist"
        custom_fc = self.temp_path / "cli_fc"

        cmd = [
            sys.executable,
            str(PROJECT_ROOT / "build.py"),
            "--out-dir", str(custom_dist),
            "--copy",
            "--freecad-mod-dir", str(custom_fc),
            "--clean",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(res.returncode, 0, msg=f"CLI failed: {res.stderr}\nStdout: {res.stdout}")
        self.assertTrue((custom_dist / "FreeCADT_TNuts_Workbench.zip").is_file())
        self.assertTrue((custom_fc / "FreeCADT_TNuts_Workbench" / "InitGui.py").is_file())


if __name__ == "__main__":
    unittest.main()
