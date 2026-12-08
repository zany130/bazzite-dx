import importlib.util
from importlib.machinery import SourceFileLoader
import json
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
    def test_adoption_restores_host_config_across_container(self):
        config={'XDG_CONFIG_HOME':"/host/config with spaces", 'XDG_CONFIG_DIRS':'/host/xdg:/etc/xdg'}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(s.os.environ, config, clear=True), \
            patch.object(s,'base',return_value=Path(tmp)), patch.object(s,'owned'), \
            patch.object(s,'acquire_lock'), patch.object(s,'capture',return_value='(false,)'), \
            patch.object(s,'check_versions'), patch.object(s,'prepare'), patch.object(s,'run') as run:
            s.launch([])
            serialized=run.call_args.args[0][-1]
            self.assertEqual(json.loads(serialized),config)
            with patch.dict(s.os.environ,{'CONTAINER_ID':s.NAME},clear=True), \
                patch.object(Path,'exists',autospec=True,side_effect=lambda path: path == Path('/run/.containerenv')), \
                patch.object(s,'make_view'), patch.object(s.shutil,'rmtree'), patch.object(s.shutil,'copytree'), \
                patch.object(s.os,'execvpe') as execvpe:
               s.inside([],serialized)
               container_env=execvpe.call_args.args[2]
               self.assertEqual(container_env['XDG_CONFIG_HOME'],str(Path(tmp)/'config'))
               self.assertEqual(container_env['XDG_CONFIG_DIRS'],str(Path(tmp)/'config-system'))
               self.assertEqual(container_env['BAZZITE_PLASMA_STORE_HOST_CONFIG'],serialized)
               self.assertEqual(execvpe.call_args.args[1], ['plasma-discover','--backends','kns-backend','--category','Plasma Addons'])
        with patch.dict(s.os.environ,container_env,clear=True), \
            patch.object(Path,'exists',return_value=True), patch.object(s,'run') as run:
            s.forward(['plasma-apply-colorscheme','Breeze'])
            forwarded=run.call_args.args[0]
            self.assertEqual(forwarded[-4:],['forward-host',serialized,'plasma-apply-colorscheme','Breeze'])
        with patch.dict(s.os.environ,{'XDG_CONFIG_HOME':'/private/config',
                                    'XDG_CONFIG_DIRS':'/private/system'},clear=True), \
            patch.object(Path,'exists',return_value=False), patch.object(s,'run') as run:
            s.forward(forwarded[-2:],json.loads(forwarded[-3]))
            env=run.call_args.kwargs['env']
            self.assertEqual({key:env[key] for key in config},config)
            self.assertEqual(env['XDG_DATA_DIRS'],str(s.base()/'discover-categories')+':'+str(s.base()/'host-view'))
    def test_adoption_restores_unset_host_config(self):
        with patch.dict(s.os.environ,{'XDG_CONFIG_HOME':'/private/config',
                                    'XDG_CONFIG_DIRS':'/private/system'},clear=True), \
            patch.object(Path,'exists',return_value=False), patch.object(s,'run') as run:
            s.forward(['plasma-apply-colorscheme','Breeze'],{})
            self.assertNotIn('XDG_CONFIG_HOME',run.call_args.kwargs['env'])
            self.assertNotIn('XDG_CONFIG_DIRS',run.call_args.kwargs['env'])
    def test_adoption_rejects_missing_or_invalid_host_config(self):
        with patch.dict(s.os.environ,{},clear=True), patch.object(Path,'exists',return_value=True), \
             patch.object(s,'run') as run:
            with self.assertRaises(RuntimeError):s.forward(['plasma-apply-colorscheme','Breeze'])
            run.assert_not_called()
        with patch.object(Path,'exists',return_value=False), patch.object(s,'run') as run:
            for config in ([], {'XDG_CONFIG_HOME':123}):
                with self.assertRaises(RuntimeError):s.forward(['plasma-apply-colorscheme','Breeze'],config)
            run.assert_not_called()
    def test_dependency_initializes_registry_alias_without_replacing_data(self):
        uri='kns://colorschemes.knsrc/api.kde-look.org/1'
        for target_exists in (False,True):
            with self.subTest(target_exists=target_exists), tempfile.TemporaryDirectory() as tmp, \
                patch.object(s,'base',return_value=Path(tmp)/'plasma-store'), patch.object(s,'run') as run:
               registry=Path(tmp)/'knewstuff3'
               target=registry/'window-decorations.knsregistry'
               if target_exists:
                   registry.mkdir()
                   target.write_text('existing data')
               s.dependency(['knshandler',uri])
               alias=registry/'aurorae.knsregistry'
               self.assertTrue(alias.is_symlink())
               self.assertEqual(alias.readlink(),Path(target.name))
               if target_exists:self.assertEqual(target.read_text(),'existing data')
               s.dependency(['knshandler',uri])
               self.assertEqual(run.call_count,2)
    def test_dependency_rejects_existing_unrelated_registry(self):
        uri='kns://colorschemes.knsrc/api.kde-look.org/1'
        for is_link in (False,True):
            with self.subTest(is_link=is_link), tempfile.TemporaryDirectory() as tmp, \
                patch.object(s,'base',return_value=Path(tmp)/'plasma-store'), patch.object(s,'run') as run:
               registry=Path(tmp)/'knewstuff3'
               registry.mkdir()
               alias=registry/'aurorae.knsregistry'
               if is_link:alias.symlink_to('other')
               else:alias.write_text('existing data')
               with self.assertRaises(RuntimeError):s.dependency(['knshandler',uri])
               if is_link:self.assertEqual(alias.readlink(),Path('other'))
               else:self.assertEqual(alias.read_text(),'existing data')
               run.assert_not_called()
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
    def test_launch_category_and_listbackends(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,'base',return_value=Path(tmp)), \
            patch.dict(s.os.environ,{'CONTAINER_ID':s.NAME},clear=True), \
            patch.object(Path,'exists',autospec=True,side_effect=lambda path: path == Path('/run/.containerenv')), \
            patch.object(s,'make_view'), patch.object(s.shutil,'rmtree'), patch.object(s.shutil,'copytree'), \
            patch.object(s.os,'execvpe') as execvpe:
            s.inside(['--listbackends'], '{}')
            self.assertEqual(execvpe.call_args.args[1], ['plasma-discover','--backends','kns-backend','--listbackends'])
            with self.assertRaises(RuntimeError):
                s.inside(['--mode','installed'], '{}')
            execvpe.assert_called_once()
    def test_category_xml_uses_untranslated_plasma_addons_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, knsrc_dir = Path(tmp), Path(tmp)/'knsrcfiles'
            knsrc_dir.mkdir()
            (knsrc_dir/'plasmoids.knsrc').write_text('[KNewStuff]\nName=Plasma Widgets & More\nCategories=Plasma 6 Extensions\n')
            (knsrc_dir/'lookandfeel.knsrc').write_text('[KNewStuff]\nName=Global Themes\n')
            stale = root/'discover-categories'/'libdiscover'/'categories'
            stale.mkdir(parents=True)
            (stale/'removed.knsrc-categories.xml').write_text('stale')
            s.write_categories(root, knsrc_dir)
            s.write_categories(root, knsrc_dir)
            written = sorted(p.name for p in stale.glob('*-categories.xml'))
            self.assertEqual(written, ['lookandfeel.knsrc-categories.xml','plasmoids.knsrc-categories.xml'])
            text = (stale/'plasmoids.knsrc-categories.xml').read_text()
            self.assertIn('<Name>Plasma Addons</Name>', text)
            self.assertIn('<Category>plasmoids.knsrc</Category>', text)
            self.assertIn('<Name>Plasma Widgets &amp; More</Name>', text)
            self.assertNotIn('InstallationCommand', text)
            (knsrc_dir/'evil.knsrc').write_text('[KNewStuff]\nName=Nope\n')
            with self.assertRaises(RuntimeError):
                s.write_categories(root, knsrc_dir)
            env = s.environment(root, root/'host-view')
            self.assertEqual(env['XDG_DATA_DIRS'], str(root/'discover-categories')+':'+str(root/'host-view'))
    def test_environment_does_not_mix_host_libraries(self):
        with patch.dict(s.os.environ,{'QT_PLUGIN_PATH':'/host/plugins','LD_LIBRARY_PATH':'/host/lib'}):
            env=s.environment(Path('/tmp/store'),Path('/tmp/view'))
            self.assertNotIn('QT_PLUGIN_PATH',env)
            self.assertNotIn('LD_LIBRARY_PATH',env)
            self.assertEqual(env['XDG_DATA_DIRS'],'/tmp/store/discover-categories:/tmp/view')
if __name__=='__main__':unittest.main()
