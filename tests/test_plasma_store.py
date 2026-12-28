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
    def test_uninstall_removes_only_the_recorded_distrobox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/s.NAME
            path.mkdir()
            (path/'ownership').write_text(s.MARKER)
            (path/'container-id').write_text('container-id')
            desktop=Path(tmp)/'applications/org.bazzite.PlasmaAddonStore.desktop'
            desktop.parent.mkdir()
            desktop.write_text('X-Bazzite-PlasmaStore=true\n')
            info={'Id':'container-id','Config':{'Labels':{'manager':'distrobox'}}}
            with patch.object(s,'base',return_value=path), \
                 patch.object(s.subprocess,'run',return_value=s.subprocess.CompletedProcess([],0)), \
                 patch.object(s,'capture',return_value=json.dumps([info])), \
                 patch.object(s,'run') as run:
                s.uninstall()
            run.assert_called_once_with(['distrobox','rm','--force','--name',s.NAME])
            self.assertFalse(desktop.exists())

    def test_uninstall_refuses_a_container_with_a_different_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/s.NAME
            path.mkdir()
            (path/'ownership').write_text(s.MARKER)
            (path/'container-id').write_text('recorded-id')
            desktop=Path(tmp)/'applications/org.bazzite.PlasmaAddonStore.desktop'
            desktop.parent.mkdir()
            desktop.write_text('X-Bazzite-PlasmaStore=true\n')
            info={'Id':'different-id','Config':{'Labels':{'manager':'distrobox'}}}
            with patch.object(s,'base',return_value=path), \
                 patch.object(s.subprocess,'run',return_value=s.subprocess.CompletedProcess([],0)), \
                 patch.object(s,'capture',return_value=json.dumps([info])), \
                 patch.object(s,'run') as run:
                with self.assertRaisesRegex(RuntimeError,'Container identity changed'):
                    s.uninstall()
            run.assert_not_called()
            self.assertTrue(desktop.exists())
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
               self.assertEqual(container_env['XDG_CONFIG_HOME'],config['XDG_CONFIG_HOME'])
               self.assertEqual(container_env['XDG_CONFIG_DIRS'],config['XDG_CONFIG_DIRS'])
               self.assertNotIn(str(Path(tmp)/'config'), container_env['XDG_CONFIG_HOME'])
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
    def test_page0_manifest_accepts_only_the_matching_package(self):
        nevra='plasma-discover-6.8.4-1.fc45.x86_64'
        iid='org.kde.discover.6.8.4.AbstractResourcesBackendFactory'
        digest='a'*64
        manifest={'bug':s.PAGE0_BUG,'plugins':{nevra:{'file':s.page0_asset_name(nevra),'sha256':digest,'iid':iid}}}
        self.assertEqual(s.page0_manifest_entry(manifest,nevra)['sha256'],digest)
        self.assertIsNone(s.page0_manifest_entry(manifest,'plasma-discover-6.8.5-1.fc45.x86_64'))
        self.assertTrue(s.page0_release_url('manifest.json').startswith('https://github.com/zany130/bazzite-dx/releases/download/kns-backend-524210/'))
        with self.assertRaises(RuntimeError):s.page0_release_url('../other.so')
        manifest['plugins'][nevra]['file']='https://example.invalid/plugin.so'
        with self.assertRaises(RuntimeError):s.page0_manifest_entry(manifest,nevra)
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
            retired=dict(stamp,status='not-published')
            self.assertIsNone(s.compatible_plugin(retired,nevra,system))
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
            self.assertEqual(mounted[mounted.index('--')+1:],['/usr/bin/plasma-discover',*argv[1:]])
            self.assertNotIn('plasma-discover',mounted)
            listed=s.discover_command(['--listbackends'])
            s.exec_discover(listed,{'HOME':'/tmp'})
            listed_mount=execvpe.call_args.args[1]
            self.assertEqual(listed_mount[listed_mount.index('--')+1:],['/usr/bin/plasma-discover',*listed[1:]])
            self.assertNotIn('plasma-discover',listed_mount)
        with patch.object(s,'installed_page_plugin',return_value=None), patch.object(s.os,'execvpe') as execvpe:
            s.exec_discover(argv,{})
            self.assertEqual(execvpe.call_args.args,('/usr/bin/plasma-discover',argv,{}))
            self.assertEqual(argv[0],'plasma-discover')
            self.assertNotIn('plasma-discover',argv[1:])
            s.exec_discover(s.discover_command(['--listbackends']),{})
            self.assertEqual(execvpe.call_args.args[1],['plasma-discover','--backends','kns-backend','--listbackends'])
        with patch.object(s,'installed_page_plugin',return_value=Path('/tmp/private-kns.so')), \
             patch.object(s.shutil,'which',return_value=None), patch.object(s.os,'execvpe') as execvpe:
            s.exec_discover(argv,{})
            self.assertEqual(execvpe.call_args.args,('/usr/bin/plasma-discover',argv,{}))
    def test_cache_downloads_a_matching_plugin_and_keeps_the_packaged_backend(self):
        iid='org.kde.discover.6.8.4.AbstractResourcesBackendFactory'
        nevra='plasma-discover-6.8.4-1.fc45.x86_64'
        payload=b'\x00'+iid.encode()+b'\x00plugin'
        digest=hashlib.sha256(payload).hexdigest()
        entry={'file':s.page0_asset_name(nevra),'sha256':digest,'iid':iid}
        with tempfile.TemporaryDirectory() as tmp:
            system=Path(tmp)/'packaged.so'
            system.write_bytes(b'\x00'+iid.encode()+b'\x00')
            store=Path(tmp)/'plasma-store'
            store.mkdir()
            original=system.read_bytes()
            real_exists=Path.exists
            def exists(path):
                return path==Path('/run/.containerenv') or real_exists(path)
            def run_cache(manifest_entry, downloaded=payload):
                def fetch(url, limit):
                    self.assertLessEqual(limit,s.PAGE0_DOWNLOAD_LIMIT)
                    if url.endswith('/manifest.json'):
                        plugins={} if manifest_entry is None else {nevra:manifest_entry}
                        return json.dumps({'bug':s.PAGE0_BUG,'plugins':plugins}).encode()
                    return downloaded
                with patch.dict(s.os.environ,{'CONTAINER_ID':s.NAME},clear=False), \
                     patch.object(Path,'exists',autospec=True,side_effect=exists), \
                     patch.object(s,'base',return_value=store), patch.object(s,'capture',return_value=nevra), \
                     patch.object(s,'SYSTEM_KNS_BACKEND',system), patch.object(s,'fetch_bytes',side_effect=fetch):
                    s.cache_page0()
            run_cache(None)
            self.assertEqual(system.read_bytes(),original)
            self.assertEqual(s.read_page0_stamp(store)['status'],'not-published')
            self.assertFalse((store/'discover-page0'/'kns-backend.so').exists())
            run_cache(entry)
            cached=store/'discover-page0'/'kns-backend.so'
            self.assertEqual(cached.read_bytes(),payload)
            self.assertEqual(s.read_page0_stamp(store)['plugin_sha256'],digest)
            self.assertEqual(system.read_bytes(),original)
            with patch.object(s,'fetch_bytes',side_effect=AssertionError('launch must not download')):
                self.assertEqual(s.compatible_plugin(s.read_page0_stamp(store),nevra,system.read_bytes()),cached)
            run_cache(dict(entry,iid='org.kde.discover.6.9.0.AbstractResourcesBackendFactory'))
            self.assertFalse(cached.exists())
            self.assertEqual(s.read_page0_stamp(store)['status'],'not-published')
            outside=Path(tmp)/'outside'
            outside.mkdir()
            (store/'discover-page0').rmdir()
            (store/'discover-page0').symlink_to(outside)
            with self.assertRaises(RuntimeError):
                run_cache(entry)
            self.assertEqual(list(outside.iterdir()),[])
    def test_setup_only_asks_the_container_to_download_the_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            with patch.object(s,'run',side_effect=lambda args,**kw: calls.append(args)):
                s.refresh_installed_page_fix(Path(tmp))
            flat=[arg for call in calls for arg in call]
            self.assertIn('cache-page0',flat)
            self.assertNotIn('builddep',flat)
            self.assertNotIn('dnf',flat)
            with patch.object(s,'run',side_effect=s.subprocess.CalledProcessError(1,['distrobox'])):
                s.refresh_installed_page_fix(Path(tmp))
    def test_host_targets_include_epoch_release_and_arch(self):
        with patch.object(s, 'capture', return_value='0:6.32.0-1.fc45.x86_64') as capture:
            targets = s.package_targets()
            self.assertEqual(set(targets), set(s.MATCH))
            self.assertEqual(targets['kf6-knewstuff'], '0:6.32.0-1.fc45.x86_64')
            self.assertEqual(capture.call_count, len(s.MATCH))
        with patch.object(s, 'capture', return_value='0:6.32.0-1.fc45.x86_64\n0:6.32.0-1.fc45.i686'):
            with self.assertRaises(RuntimeError):
                s.package_targets()

    def test_versionlock_exact_evr(self):
        import tomllib
        targets = {'kf6-knewstuff': '0:6.32.0-1.fc45.x86_64',
                   'kf6-kpackage': '1:6.32.0-2.fc45.x86_64'}
        data = tomllib.loads(s.versionlock_text(targets))
        self.assertEqual(data['version'], '1.0')
        self.assertEqual([entry['name'] for entry in data['packages']], list(targets))
        for entry in data['packages']:
            self.assertEqual(entry['conditions'], [{
                'key': 'evr', 'comparator': '=', 'value': targets[entry['name']].rsplit('.', 1)[0]}])

    def test_sync_only_executes_root_in_container(self):
        targets = {'kf6-knewstuff': '0:6.32.0-1.fc45.x86_64'}
        with patch.object(s, 'package_targets', return_value=targets), \
             patch.object(s, 'capture', side_effect=['45', '45']), \
             patch.object(s, 'run') as run:
            s.sync_packages()
            command = run.call_args.args[0]
            self.assertEqual(command[:7], ['podman', 'exec', '--user', '0', s.NAME, '/usr/bin/python3', '-c'])
            compile(command[7], '<container-sync>', 'exec')
            self.assertEqual(json.loads(command[8]), [targets, s.PACKAGES])
        with patch.object(s, 'package_targets', return_value=targets), \
             patch.object(s, 'capture', side_effect=['45', '44']), \
             patch.object(s, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'Fedora release mismatch'):
                s.sync_packages()
            run.assert_not_called()

    def test_sync_dnf_failure_reports_exact_build_problem(self):
        with patch.object(s, 'package_targets', return_value={}), \
             patch.object(s, 'capture', side_effect=['45', '45']), \
             patch.object(s, 'run', side_effect=s.subprocess.CalledProcessError(1, ['podman'])):
            with self.assertRaisesRegex(RuntimeError, 'Unable to synchronize exact host RPM builds'):
                s.sync_packages()

if __name__=='__main__':unittest.main()
