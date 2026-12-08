import hashlib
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
    def test_page0_fix_is_one_token_and_stops_when_upstream_changes(self):
        broken='before\n'+s.INSTALLED_PAGE_NEEDLE+');\nafter\n'
        self.assertEqual(s.page0_state(broken),'needs-patch')
        fixed=s.apply_page_fix(broken)
        self.assertEqual(fixed.count(s.INSTALLED_PAGE_FIX),1)
        self.assertNotIn('-1, ENGINE_PAGE_SIZE',fixed)
        self.assertEqual(s.page0_state(fixed),'upstream-fixed')
        self.assertEqual(s.page0_state('no request here'),'unrecognized')
        self.assertEqual(s.page0_state('uses ENGINE_PAGE_SIZE differently'),'upstream-fixed')
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'libdiscover/backends/KNSBackend/KNSBackend.cpp'
            source.parent.mkdir(parents=True)
            source.write_text('nothing')
            with self.assertRaises(RuntimeError):s.patch_discover_source(tmp)
            source.write_text(broken)
            self.assertEqual(s.patch_discover_source(tmp),'needs-patch')
            self.assertIn(s.INSTALLED_PAGE_FIX,source.read_text())
            self.assertEqual(s.patch_discover_source(tmp),'upstream-fixed')
            nested=Path(tmp)/'BUILD'/'plasma-discover-6.8.4-build'/'discover-6.8.4'
            shutil_source=nested/'libdiscover/backends/KNSBackend/KNSBackend.cpp'
            shutil_source.parent.mkdir(parents=True)
            shutil_source.write_text(broken)
            (nested/'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.16)\n')
            (nested.parent/'SPECPARTS').mkdir()
            self.assertEqual(s.discover_source_root(Path(tmp)/'BUILD'), nested)
            (nested/'.git').mkdir()
            with self.assertRaises(RuntimeError):s.discover_source_root(Path(tmp)/'BUILD')
    def test_page0_cache_rejects_a_different_discover_build(self):
        iid='org.kde.discover.6.8.4.AbstractResourcesBackendFactory'
        system=b'\x00'+iid.encode()+b'\x00'
        other=b'\x00org.kde.discover.6.9.0.AbstractResourcesBackendFactory\x00'
        self.assertEqual(s.plugin_iid(system),iid)
        self.assertIsNone(s.plugin_iid(system+other))
        with tempfile.TemporaryDirectory() as tmp:
            plugin=Path(tmp)/'kns-backend.so'
            plugin.write_bytes(system)
            nevra='plasma-discover-6.8.4-1.fc45.x86_64'
            stamp={'bug':s.PAGE0_BUG,'status':'patched','discover_nevra':nevra,'system_iid':iid,
                   'plugin_iid':iid,'plugin':str(plugin),'plugin_sha256':hashlib.sha256(system).hexdigest()}
            self.assertEqual(s.compatible_plugin(stamp,nevra,system),plugin)
            self.assertIsNone(s.compatible_plugin(stamp,'plasma-discover-6.8.5-1.fc45.x86_64',system))
            self.assertIsNone(s.compatible_plugin(stamp,nevra,other))
            plugin.write_bytes(system+b'changed')
            self.assertIsNone(s.compatible_plugin(stamp,nevra,system))
            retired=dict(stamp,status='upstream-fixed')
            self.assertTrue(s.page0_current(retired,nevra,system))
            self.assertIsNone(s.compatible_plugin(retired,nevra,system))
            unavailable={'bug':s.PAGE0_BUG,'status':'unavailable','discover_nevra':nevra,'system_iid':iid}
            self.assertFalse(s.page0_current(unavailable,nevra,system))
            plugin.unlink()
            plugin.symlink_to('/usr/lib64/qt6/plugins/discover/kns-backend.so')
            self.assertIsNone(s.compatible_plugin(stamp,nevra,system))
    def test_launch_bind_mounts_only_a_compatible_cached_backend(self):
        argv=s.discover_command([])
        self.assertEqual(argv,['plasma-discover','--backends','kns-backend','--category','Plasma Addons'])
        with patch.object(s,'installed_page_plugin',return_value=Path('/tmp/private-kns.so')), \
             patch.object(s.shutil,'which',return_value='/usr/bin/bwrap'), \
             patch.object(s.os,'execvpe') as execvpe:
            s.exec_discover(argv,{'HOME':'/tmp'})
            mounted=execvpe.call_args.args[1]
            self.assertEqual(execvpe.call_args.args[0],'bwrap')
            self.assertEqual(mounted[:6],['bwrap','--dev-bind','/','/','--bind','/tmp/private-kns.so'])
            self.assertEqual(mounted[-len(argv):],argv)
        with patch.object(s,'installed_page_plugin',return_value=None), patch.object(s.os,'execvpe') as execvpe:
            s.exec_discover(argv,{})
            self.assertEqual(execvpe.call_args.args,('/usr/bin/plasma-discover',argv,{}))
        with patch.object(s,'installed_page_plugin',return_value=Path('/tmp/private-kns.so')), \
             patch.object(s.shutil,'which',return_value=None), patch.object(s.os,'execvpe') as execvpe:
            s.exec_discover(argv,{})
            self.assertEqual(execvpe.call_args.args[0],'/usr/bin/plasma-discover')
    def test_failed_or_fixed_build_never_replaces_the_packaged_backend(self):
        iid='org.kde.discover.6.8.4.AbstractResourcesBackendFactory'
        nevra='plasma-discover-6.8.4-1.fc45.x86_64'
        with tempfile.TemporaryDirectory() as tmp:
            system=Path(tmp)/'packaged.so'
            system.write_bytes(b'\x00'+iid.encode()+b'\x00')
            store=Path(tmp)/'plasma-store'
            store.mkdir()
            original=system.read_bytes()
            real_exists=Path.exists
            def exists(path):
                return path==Path('/run/.containerenv') or real_exists(path)
            def run_ensure(build):
                with patch.dict(s.os.environ,{'CONTAINER_ID':s.NAME},clear=False), \
                     patch.object(Path,'exists',autospec=True,side_effect=exists), \
                     patch.object(s,'base',return_value=store), patch.object(s,'capture',return_value=nevra), \
                     patch.object(s,'SYSTEM_KNS_BACKEND',system), patch.object(s,'build_page0_plugin',side_effect=build):
                    s.ensure_page0()
            run_ensure(RuntimeError('compile failed'))
            self.assertEqual(system.read_bytes(),original)
            self.assertEqual(s.read_page0_stamp(store)['status'],'unavailable')
            self.assertFalse((store/'discover-page0'/'kns-backend.so').exists())
            def fixed_build(work, destination):
                return 'upstream-fixed'
            run_ensure(fixed_build)
            self.assertEqual(s.read_page0_stamp(store)['status'],'upstream-fixed')
            self.assertFalse((store/'discover-page0'/'kns-backend.so').exists())
            outside=Path(tmp)/'outside'
            outside.mkdir()
            linked=store/'discover-page0'
            if linked.exists():
                linked.rmdir()
            linked.symlink_to(outside)
            (store/s.PAGE0_STAMP).unlink()
            with patch.dict(s.os.environ,{'CONTAINER_ID':s.NAME},clear=False), \
                 patch.object(Path,'exists',autospec=True,side_effect=exists), \
                 patch.object(s,'base',return_value=store), patch.object(s,'capture',return_value=nevra), \
                 patch.object(s,'SYSTEM_KNS_BACKEND',system):
                with self.assertRaises(RuntimeError):
                    s.ensure_page0()
            self.assertEqual(list(outside.iterdir()),[])
            self.assertTrue(linked.is_symlink())
    def test_setup_rebuilds_only_when_the_cached_workaround_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(s,'capture',return_value='no') as capture, patch.object(s,'run') as run:
                s.refresh_installed_page_fix(Path(tmp))
                self.assertIn('page0-needed',capture.call_args.args[0])
                run.assert_not_called()
            calls=[]
            with patch.object(s,'capture',return_value='yes'), patch.object(s,'run',side_effect=lambda args,**kw: calls.append(args)):
                s.refresh_installed_page_fix(Path(tmp))
            flat=[arg for call in calls for arg in call]
            self.assertIn('builddep',flat)
            self.assertIn('ensure-page0',flat)
            self.assertNotIn('rpm-ostree',flat)
            with patch.object(s,'capture',side_effect=s.subprocess.CalledProcessError(1,['distrobox'])), \
                 patch.object(s,'run') as run:
                s.refresh_installed_page_fix(Path(tmp))
                run.assert_not_called()
if __name__=='__main__':unittest.main()
