from yt_notes.downloader import Downloader


def spoken_elsewhere(info, auto):
    d = Downloader("url")
    d.info = info
    return d._spoken_in_other_language(auto)


def test_uses_original_language_from_youtube():
    assert spoken_elsewhere({"language": "ta"}, {"ta-orig": [], "en": []})          # Tamil video, English dub
    assert not spoken_elsewhere({"language": "en-US"}, {"hi-orig": [], "en-orig": []})  # English video, many dubs


def test_falls_back_to_orig_caption_tracks():
    assert spoken_elsewhere({}, {"ta-orig": [], "en": []})
    assert not spoken_elsewhere({}, {"bn-orig": [], "en-orig": [], "hi-orig": []})
    assert not spoken_elsewhere({}, {"en": []})
