"""Reject incomplete geometry and keep pinned engine adaptation fail-closed."""
import unittest
from pathlib import Path
from retrorecomp import snes_video, supernintendo
from retrorecomp.console16 import reference_differences
from retrorecomp.core import ConversionError

class SnesVideoTests(unittest.TestCase):
    def test_geometry_is_required_and_modes_are_preserved(self):
        profile={'video_scope':'standard_ppu'}
        for width in (256,512):
            for height in (224,239):
                for density in (1,2):
                    valid=dict(frames=3600,visible_frames=1,pcm_nonzero=1,
                        visible_width=width,active_raster_height=height,
                        visible_height=height*density,output_row_density=density,captured_rows=height)
                    supernintendo.validate_activity(profile,[valid])
                    for key in ('visible_width','active_raster_height','visible_height','output_row_density','captured_rows'):
                        bad=dict(valid);bad.pop(key)
                        with self.subTest(key=key),self.assertRaises(ConversionError):
                            supernintendo.validate_activity(profile,[bad])
                    with self.assertRaises(ConversionError):
                        supernintendo.validate_activity(profile,[dict(valid,captured_rows=height-1)])
        with self.assertRaises(ConversionError):
            supernintendo.validate_activity(profile,[dict(valid,pcm_nonzero=0)])
    def test_geometry_mismatch_is_a_reference_failure(self):
        a=dict(captured_rows=239,visible_width=512,visible_height=478,active_raster_height=239,
               output_row_density=2,field_parity=1)
        for key in a:
            b=dict(a);b[key]+=1
            self.assertIn(key,reference_differences('snes',a,b))
    def test_unrecognized_engine_hooks_fail_closed(self):
        for adapt in (snes_video.legacy,snes_video.ppu,snes_video.frame_driver,snes_video.bus):
            with self.assertRaises(ConversionError):adapt('unknown engine source')

class PrecisionModeTests(unittest.TestCase):
    """G10, rule 13: each PPU shortcut keeps its pinned version, chosen at run time by rr_sn_exact (no build define)."""
    def adapted(self):
        pinned=Path(__file__).resolve().parents[1]/'.deps/snesrecomp/runner/src/snes/ppu_legacy.c'
        if not pinned.exists():self.skipTest('pinned SNES engine not present')
        return snes_video.legacy(pinned.read_text(encoding='utf-8'))
    def test_one_runtime_switch_replaces_the_build_defines(self):
        text=self.adapted()
        self.assertNotIn('RR_SN_BG_CACHE_REFERENCE',text);self.assertNotIn('RR_SN_LINE_REFERENCE',text)
        self.assertEqual(text.count('bool rr_sn_exact;'),1)
        self.assertIn('return rr_sn_exact ? rr_sn_sample_bg_reference(',text)
        self.assertIn('if (!rr_sn_exact) rr_sn_line_begin(ppu, line);',text)
    def test_the_pinned_resolver_is_in_every_build_and_never_calls_a_shortcut(self):
        text=self.adapted()
        self.assertIn('if (rr_sn_exact) return rr_sn_resolve_reference(ppu, x, y, sub, r, g, b);',text)
        body=text[text.index('static int rr_sn_resolve_reference(Ppu *ppu'):]
        body=body[:body.index('\n}\n')]
        for shortcut in ('rr_sn_layers','rr_sn_line','rr_sn_sample_bg_cached','ppu_sample_bg(','ppu_resolve_pixel('):
            self.assertNotIn(shortcut,body)
        self.assertIn('IS_SCREEN_ENABLED(ppu, sub, curLayer)',body)
    def test_the_palette_bus_winner_is_recorded_by_both_resolvers(self):
        from retrorecomp import snes_ppu_bus
        text=snes_ppu_bus.legacy(self.adapted())   # in the conversion's order
        body=text[text.index('static int rr_sn_resolve_reference(Ppu *ppu'):]
        self.assertIn('rr_sn_resolved_palette=pixel&255;',body[:body.index('\n}\n')])
        self.assertEqual(text.count('rr_sn_resolved_palette=pixel&255;'),2)

if __name__=='__main__':unittest.main()
