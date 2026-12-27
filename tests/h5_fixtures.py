"""Small, readable stage products for scan and processing tests."""
from pathlib import Path

import h5py


def write_product(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as handle:
        if path.name.endswith("_HD_output.h5"):
            for name in ("moment0", "moment1", "moment2"):
                handle[name] = [[[1.0]]]
        elif path.name.endswith("_DV.h5"):
            for vessel in ("artery", "vein"):
                handle[f"segmentation/Retina/{vessel}_mask"] = [[True]]
        else:
            handle["Processing/Metrics/waveform_shape_metrics/artery/global/raw/RI"] = [0.7]
