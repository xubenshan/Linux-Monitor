"""Verify build IDs and account for resident module code/data and allocated pages."""
import csv
from pathlib import Path
import os
import re
import subprocess as sp

page = os.sysconf("SC_PAGESIZE")
with open("raw/modules.csv", "x") as f:
    out = csv.writer(f)
    out.writerow(["module", "version", "core_bytes", "page_bytes", "rows", "row_bytes",
                  "request_bytes", "order", "allocated_bytes"])
    for m, row in [("cpu_stat_collector", "cpu_stat"), ("softirq_collector", "softirq_stat")]:
        driver = Path("/sys/module")/m
        obj = Path(".work/kmod")/(m+".ko")
        src = obj.with_suffix(".c").read_text()
        def field(name):
            return (driver/name).read_text().strip()
        assert field("initstate") == "live"
        note = ".note.gnu.build-id"
        tmp = Path(".work")/(m+".note")
        sp.run(["objcopy", "--dump-section", f"{note}={tmp}", str(obj),
                str(tmp)+".obj"], check=True)
        assert tmp.read_bytes() == (driver/"notes"/note).read_bytes()
        info = sp.check_output(["readelf", "--debug-dump=info", obj], text=True)
        size = int(re.search(r"DW_AT_name\s*: .*: "+row+r"\n.*DW_AT_byte_size\s*: (\d+)", info)[1])
        count = int(re.search(r"#define MAX_CPUS\s+(\d+)", src)[1])
        assert "PAGE_ALIGN(sizeof(struct "+row+") * MAX_CPUS)" in src
        assert "__get_free_pages(" in src and "get_order(data_size)" in src
        pages = (count*size+page-1)//page
        order = (pages-1).bit_length()
        out.writerow([m, field("version"), int(field("coresize")), page, count,
                      size, pages*page, order, page << order])
        print(m, "build ID matches", "coresize", field("coresize"), "buffer", page << order)
