import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from prepare_vintext import convert


class PrepareVintextTest(unittest.TestCase):
    def test_crops_preserve_vietnamese_and_test_split(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "vietnamese"
            for name in ("train_images", "test_image", "labels"):
                (root / name).mkdir(parents=True)
            image = np.full((50, 120, 3), 255, dtype=np.uint8)
            for split, image_id, label in (("train_images", 1, "Cửa hàng"), ("test_image", 2, "Tổng, tiền")):
                cv2.imwrite(str(root / split / f"im{image_id}.jpg"), image)
                (root / "labels" / f"gt_{image_id}.txt").write_text(
                    f"0,0,100,0,100,30,0,30,{label}\n", encoding="utf-8"
                )
            output = Path(temporary) / "output"
            counts = convert(root, output)
            self.assertEqual(counts["test"], 1)
            self.assertEqual(counts["train"] + counts["val"], 1)
            self.assertIn("Tổng, tiền", (output / "test_list.txt").read_text(encoding="utf-8"))
            for split in ("train", "val", "test"):
                for row in (output / f"{split}_list.txt").read_text(encoding="utf-8").splitlines():
                    image_path, text = row.split("\t", 1)
                    self.assertTrue((output / image_path).is_file())
                    self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
