import json
import os


class PresetManager:
    def __init__(self, presets_dir="presets"):
        self.presets_dir = presets_dir
        os.makedirs(presets_dir, exist_ok=True)

    def save(self, name, data):
        path = os.path.join(self.presets_dir, f"{name}.json")
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def load(self, name):
        path = os.path.join(self.presets_dir, f"{name}.json")
        with open(path, encoding='utf-8') as f:
            return json.load(f)

    def list_presets(self):
        if not os.path.exists(self.presets_dir):
            return []
        return sorted(f[:-5] for f in os.listdir(self.presets_dir) if f.endswith('.json'))

    def delete(self, name):
        path = os.path.join(self.presets_dir, f"{name}.json")
        if os.path.exists(path):
            os.remove(path)
