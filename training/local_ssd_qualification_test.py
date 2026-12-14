import os,tempfile,unittest
from pathlib import Path
from local_ssd_qualification import mount_for,preflight,run
class SSD(unittest.TestCase):
    def test_mount_longest_and_escape(self):
        lines='1 0 8:1 / / rw - ext4 /dev/sda1 rw\n2 1 8:1 /data /test\\040drive rw - ext4 /dev/sda1 rw\n3 1 0:27 / /other rw - overlay overlay rw'
        self.assertEqual(mount_for('/test drive/data',lines,'8:1')['mount'],'/test drive')
        with self.assertRaises(ValueError):mount_for('/test drive/data',lines,'8:2')
    def test_current_unsupported(self):
        with tempfile.TemporaryDirectory() as d:
            dev=Path(d).stat().st_dev;device=f'{os.major(dev)}:{os.minor(dev)}'
            # Inject a mount description only to test refusal, never touch a device.
            with tempfile.TemporaryDirectory() as t:
                m=Path(t)/'mount';m.write_text(f'1 0 {device} / / rw - overlay overlay rw\n')
                with self.assertRaises(ValueError):preflight(d,device,mountinfo=m)
            with self.assertRaises(ValueError):preflight(d,'65535:65535')
            with self.assertRaises(ValueError):run(d,device,False)
    def test_mock_block_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);dev=root.stat().st_dev;device=f'{os.major(dev)}:{os.minor(dev)}';sysroot=root/'sys';block=sysroot/'devices/pci/nvme0n1';(block/'queue').mkdir(parents=True);(block/'queue/rotational').write_text('0\n');(sysroot/'dev/block').mkdir(parents=True);(sysroot/'dev/block'/device).symlink_to(block);m=root/'mount';m.write_text(f'1 0 {device} / / rw - ext4 /dev/nvme0n1 rw\n')
            self.assertEqual(preflight(root,device,sysroot,m)['drive'],'nvme0n1');(block/'queue/rotational').write_text('1\n')
            with self.assertRaises(ValueError):preflight(root,device,sysroot,m)
if __name__=='__main__':unittest.main()
