import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

loader=SourceFileLoader('store',str(Path(__file__).parents[1]/'system_files/usr/libexec/bazzite-plasma-store'))
spec=importlib.util.spec_from_loader('store',loader)
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)

class StoreTests(unittest.TestCase):
    def test_recipe_helper_is_shipped_and_imported(self):
        root=Path(__file__).parents[1]
        helper=root/'system_files/usr/libexec/bazzite-plasma-store'
        recipe=root/'system_files/usr/share/ublue-os/just/95-bazzite-dx.just'
        self.assertTrue(helper.stat().st_mode & 0o111)
        self.assertIn('exec /usr/libexec/bazzite-plasma-store setup',recipe.read_text())
        self.assertIn('import "/usr/share/ublue-os/just/95-bazzite-dx.just"',
                      (root/'build_files/stages/08-services.sh').read_text())
        self.assertIn('COPY --from=ctx /system_files /',(root/'Containerfile').read_text())

    def test_live_store_blocks_setup_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            first=s.acquire_lock(Path(tmp))
            try:
                with self.assertRaises(RuntimeError):s.acquire_lock(Path(tmp))
            finally:first.close()
    def test_reject_unreviewed_command(self):
        for key in ['InstallationCommand','UninstallCommand','AdoptionCommand']:
            with self.assertRaises(RuntimeError):
                s.rewrite(f'[KNewStuff]\n{key}=sh -c %f\n',Path('/tmp/script'))
    def test_reject_changed_arguments(self):
        with self.assertRaises(RuntimeError):
            s.rewrite('[KNewStuff]\nAdoptionCommand=plasma-apply-colorscheme --reset %f\n',Path('/tmp/script'))
    def test_placeholder_is_not_double_quoted(self):
        result=s.rewrite('[KNewStuff]\nAdoptionCommand=plasma-apply-colorscheme %f\n',Path("/tmp/a space's/script"))
        self.assertIn("'\"'\"'",result)
        self.assertTrue(result.endswith(' %f\n'))
    def test_host_configs_preserve_categories_and_registry_alias(self):
        src='[KNewStuff]\nAliasFor=window-decorations\nCategories=Plasma 6 Extensions\nTagFilter=abc==6\n'
        self.assertEqual(src,s.rewrite(src,Path('/tmp/script')))
    def test_only_reviewed_dependencies(self):
        for args in [['appstreamhandler','appstream://pkg'],['knshandler','kns://sddmtheme.knsrc/api.kde-look.org/1'],['knshandler','kns://colorschemes.knsrc/evil.example/1'],['knshandler','kns://colorschemes.knsrc/api.kde-look.org/1?exec=x']]:
            with self.assertRaises(RuntimeError):s.dependency(args)
    def test_adoption_argv_not_shell(self):
        value="/home/test/a space's $(touch BAD);.colors"
        with patch.object(s,'run') as run:
            s.forward(['plasma-apply-colorscheme',value])
            self.assertEqual(run.call_args.args[0],['/usr/bin/plasma-apply-colorscheme',value])
    def test_refuse_option_as_target(self):
        with self.assertRaises(RuntimeError):s.forward(['plasma-apply-colorscheme','--reset'])
    def test_refuse_unowned_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):s.owned(Path(tmp))
    def test_desktop_has_no_default_handlers(self):
        text=s.desktop_text(Path('/tmp/a $b%/store.py'))
        self.assertNotIn('MimeType',text)
        self.assertNotIn('DBusActivatable',text)
        self.assertIn('Name=Plasma Add-on Store (Discover)\n',text)
        self.assertIn('Discover',next(line for line in text.splitlines() if line.startswith('Keywords=')).split('=',1)[1].split(';'))
        self.assertIn('%%',text)
    def test_environment_does_not_mix_host_libraries(self):
        with patch.dict(s.os.environ,{'QT_PLUGIN_PATH':'/host/plugins','LD_LIBRARY_PATH':'/host/lib'}):
            env=s.environment(Path('/tmp/store'),Path('/tmp/view'))
            self.assertNotIn('QT_PLUGIN_PATH',env)
            self.assertNotIn('LD_LIBRARY_PATH',env)
            self.assertEqual(env['XDG_DATA_DIRS'],'/tmp/view')
if __name__=='__main__':unittest.main()
