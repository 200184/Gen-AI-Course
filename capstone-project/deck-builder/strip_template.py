"""Step 1 of the deck build: remove the sample slides from the UST template.

Usage:
    python strip_template.py ust-pptx-template.pptx base_empty.pptx

Then unzip base_empty.pptx, drop the orphaned slide/media/chart parts
(the pptx skill's clean.py does this), and zip it back as base_clean.pptx.
Removing slides and adding new ones in the same python-pptx session
corrupts the file, so step 2 (build_ust_deck.py) must run separately.
"""
import sys
from pptx import Presentation

prs = Presentation(sys.argv[1])
sld_ids = prs.slides._sldIdLst
for sld_id in list(sld_ids):
    sld_ids.remove(sld_id)
prs.save(sys.argv[2])
print("saved", sys.argv[2])
