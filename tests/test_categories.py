from floop.categories import classify


class Model:
    name = ""


class VisionModel(Model):
    pass


class ImageModel(Model):
    pass


class AudioModel(Model):
    pass


class VideoModel(Model):
    pass


def test_registry_classes_win():
    assert classify(VisionModel(), "gpt-4o")[1] == "vision"
    assert "vision" in classify(VisionModel(), "gpt-4o")[0]
    assert classify(ImageModel(), "flux")[1] == "image"
    assert classify(AudioModel(), "gpt-4o-mini-tts")[1] == "audio"
    assert classify(VideoModel(), "veo-3")[1] == "video"
    assert classify(Model(), "gpt-4")[1] == "text"


def test_name_fallback_for_plain_models():
    cats, primary = classify(Model(), "qwen2.5-vl-72b")
    assert "vision" in cats and primary == "vision"
    cats, primary = classify(Model(), "flux-pro")
    assert "image" in cats and primary == "image"
    cats, primary = classify(Model(), "dall-e-3")
    assert primary == "image"
    cats, primary = classify(Model(), "llama-3.3-70b")
    assert cats == ["text"] and primary == "text"


def test_vision_models_also_do_text():
    cats, _ = classify(VisionModel(), "gpt-4o")
    assert "text" in cats and "vision" in cats
