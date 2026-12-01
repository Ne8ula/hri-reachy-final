"""Build the game's twelve original, self-contained glTF models offline."""

import json
import struct
from pathlib import Path

import cv2
import numpy as np


OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "planets"
WORLDS = ("Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
          "Ceres", "Pluto", "Haumea", "Makemake", "Eris")


def rgb(hex_color):
    return np.frombuffer(bytes.fromhex(hex_color), dtype=np.uint8).astype(float)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, weight):
    return a + (b - a) * weight[..., None]


def texture(name):
    # Sample at texel centres. Every marking wraps continuously around longitude.
    lon, lat = np.meshgrid(((np.arange(768) + .5) / 768 - .5) * 2 * np.pi,
                           (.5 - (np.arange(384) + .5) / 384) * np.pi)
    x = np.cos(lat) * np.sin(lon)
    y = np.sin(lat)
    z = np.cos(lat) * np.cos(lon)
    field = (.46 * np.sin(3*x + 4*z - 2*y) + .31 * np.cos(5*y + 2*z + x)
             + .17 * np.sin(8*x - 3*z + 4*y) + .06 * np.cos(14*z + 7*y))

    def oval(cx, cy, width, height):
        dx = np.arctan2(np.sin(lon-cx), np.cos(lon-cx)) / width
        return np.hypot(dx, (lat-cy)/height)

    belts = {
        "Saturn": ("dfaf81", "ebc598 dba77d eec69b d7a581 f0c899 dcb286 e9c09a cfa282 e3b89b"),
        "Jupiter": ("e6c9a9", "c19984 e6ceb4 b78268 edd7b9 c18b6b e2bd97 f0dcc3 b99079 c9ab95"),
        "Uranus": ("96d3d1", "9acccc b4ddda a3d5d3 8fcacb a5d5d5 addbd9 98ccce a6d6d6 b1ddda"),
        "Neptune": ("6695cb", "648ac4 799fcf 638cc4 7aa4d3 5f8bc4 769dd0 86aad7 6794c8 83a8d4"),
        "Venus": ("e6bc82", "d3a878 ebd0a1 e6c392 f2d8ad deb888 e9c79a f6dcad e4ba89 f2d5aa"),
    }
    if name in belts:
        base, palette = belts[name]
        color = np.broadcast_to(rgb(base), (*lat.shape, 3)).copy()
        wave = np.cos(lat) * (.55*np.sin(2*lon + lat) + .45*np.sin(3*lon - 3*lat))
        bend = {"Saturn": .017, "Venus": .16, "Jupiter": .061, "Neptune": .04, "Uranus": .014}
        level = lat + bend[name] * wave
        for edge, paint in zip((-.99, -.77, -.57, -.32, -.15, .08, .29, .50, .79), palette.split()):
            color = mix(color, rgb(paint), smooth((level-edge)/.012))
        if name == "Jupiter":
            storm = oval(-.38, -.34, .31, .13)
            for radius, paint in [(1.24,"e8c6a5"), (1.03,"bb7e65"), (.76,"cc9372"), (.42,"ba8069")]:
                color = mix(color, rgb(paint), smooth((radius-storm)/.09))
        if name == "Neptune":
            color = mix(color, rgb("527eb6"), smooth((1-oval(.31,-.24,.26,.09))/.18))
            color = mix(color, rgb("c5d9e8"), smooth((1-oval(.19,-.12,.20,.021))/.16))
    else:
        palettes = {"Mercury": ("928a88","afa59b","c3b9aa"), "Mars": ("ae6049","d58960","e2a176"),
                    "Ceres": ("6e7982","909ba1","a5afb1"), "Pluto": ("aa7c6a","ccaa91","dec7aa"),
                    "Haumea": ("bcc1c8","d7d6d3","e7e4dd"), "Makemake": ("975e51","b97760","cb9075"),
                    "Eris": ("becbd4","dde1e1","ebeae2")}
        low, middle, high = map(rgb, palettes[name])
        color = mix(low, middle, .35 + .65*smooth((field+.38)/.52))
        color = mix(color, high, .70*smooth((field-.21)/.31))
        if name in ("Mercury", "Ceres"):
            rng = np.random.default_rng(82 if name == "Mercury" else 36)
            # Work on the unit sphere so crater bowls keep their round shape at the poles.
            for _ in range(48 if name == "Mercury" else 28):
                a, b, radius = rng.uniform(-np.pi,np.pi), np.arcsin(rng.uniform(-1,1)), rng.uniform(.035,.19)
                dot = x*np.sin(a)*np.cos(b) + y*np.sin(b) + z*np.cos(a)*np.cos(b)
                distance = np.sqrt(np.maximum(0, 2-2*dot)) / radius
                color = mix(color, low*.90, .32*smooth((.97-distance)/.31))
                color += (np.exp(-((distance-1)/.13)**2)*(8+4*field))[...,None]
            if name == "Ceres":
                for a,b,w in [(-.28,.15,.045),(-.21,.16,.022)]:
                    color = mix(color, rgb("e5dfcd"), smooth((1-oval(a,b,w,w*.7))/.16))
        elif name == "Mars":
            rift = -.10 + .032*np.sin(lon*13) + .012*np.cos(lon*29) + .15*lon
            canyon = oval(-.45, rift, .47, .028)
            color = mix(color, rgb("985c4c"), .68*smooth((1-canyon)/.47))
            color = mix(color, rgb("a9644e"), .63*smooth((field+.06)/.18) * smooth((.3-y)/.3))
            color = mix(color, rgb("ebdac4"), smooth((abs(lat)+.072*field-1.21)/.045))
        elif name == "Pluto":
            # Two rounded lobes narrow into one ice plain below the equator.
            dx = np.arctan2(np.sin(lon+.12), np.cos(lon+.12))/.49
            dy = (lat+.02)/.45
            heart = dx*dx + (dy-.54*np.abs(dx+.12)**.65-.21*dx)**2
            coast = .14*np.sin(10*lat+4*lon) + .07*np.sin(19*lon-6*lat)
            color = mix(color, rgb("e2cbb0"), smooth((1-heart+coast)/.17))
        elif name == "Haumea":
            color = mix(color, rgb("bb9d96"), .67*smooth((1-oval(-.66,-.20,.37,.24))/.4))
    color += (.95*field)[...,None]
    image = np.clip(color, 0, 255).astype(np.uint8)[:,:,::-1]
    return cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 9])[1].tobytes()


class GLB:
    def __init__(self):
        self.bin = bytearray()
        self.doc = {"asset":{"version":"2.0","generator":"ASTROBOT planet studio"}, "scene":0,
                    "scenes":[{"nodes":[0]}], "nodes":[{"mesh":0}], "meshes":[{"primitives":[]}],
                    "materials":[], "bufferViews":[], "accessors":[]}

    def view(self, data):
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        views = self.doc["bufferViews"]
        views.append({"buffer":0,"byteOffset":len(self.bin),"byteLength":len(data)})
        self.bin.extend(data)
        return len(views)-1

    def accessor(self, array, kind, bounds=False):
        indices = kind == "SCALAR"
        array = np.ascontiguousarray(array, dtype="<u2" if indices else "<f4")
        entry = {"bufferView":self.view(array.tobytes()), "componentType":5123 if indices else 5126,
                 "count":len(array), "type":kind}
        if bounds:
            entry.update(min=array.min(axis=0).tolist(), max=array.max(axis=0).tolist())
        self.doc["accessors"].append(entry)
        return len(self.doc["accessors"])-1

    def surface(self, positions, normals, material, uv=None):
        rows, cols, _ = positions.shape
        base = (np.arange(rows-1)[:,None]*cols + np.arange(cols-1)).ravel()
        indices = np.stack([base,base+cols,base+1,base+1,base+cols,base+cols+1],axis=1).ravel()
        attrs = {"POSITION":self.accessor(positions.reshape(-1,3),"VEC3",True),
                 "NORMAL":self.accessor(normals.reshape(-1,3),"VEC3")}
        if uv is not None:
            attrs["TEXCOORD_0"] = self.accessor(uv.reshape(-1,2),"VEC2")
        self.doc["meshes"][0]["primitives"].append(
            {"attributes":attrs,"indices":self.accessor(indices,"SCALAR"),"material":material})

    def write(self, path):
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        self.doc["buffers"] = [{"byteLength":len(self.bin)}]
        header = json.dumps(self.doc,separators=(",",":")).encode()
        header += b" " * (-len(header) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28+len(header)+len(self.bin))
                         + struct.pack("<I4s",len(header),b"JSON") + header
                         + struct.pack("<I4s",len(self.bin),b"BIN\0") + self.bin)


def ring(model, inner, outer, paint, height):
    # The bevel catches the studio light even when the rings are almost edge-on.
    bevel = min(height, (outer-inner)*.18)
    profile = np.array([(inner,-height+bevel*.5),(inner,height-bevel*.5),(inner+bevel,height),
                        (outer-bevel,height),(outer,height-bevel*.5),(outer,-height+bevel*.5),
                        (outer-bevel,-height),(inner+bevel,-height),(inner,-height+bevel*.5)])
    angle = np.linspace(0,2*np.pi,145)
    radial = np.stack((np.sin(angle),np.zeros_like(angle),np.cos(angle)),axis=-1)
    up = np.array([0,1,0])
    direction = np.diff(profile,axis=0)
    normals = np.stack((-direction[:,1],direction[:,0]),axis=-1)
    normals /= np.linalg.norm(normals,axis=1,keepdims=True)
    normals += np.roll(normals,1,axis=0)
    normals /= np.linalg.norm(normals,axis=1,keepdims=True)
    normals = np.vstack((normals,normals[:1]))
    def revolve(section):
        return section[:,0,None,None]*radial + section[:,1,None,None]*up
    srgb = rgb(paint) / 255
    linear = np.where(srgb<=.04045, srgb/12.92, ((srgb+.055)/1.055)**2.4)
    model.doc["materials"].append({"pbrMetallicRoughness":{"baseColorFactor":[*linear,1],
                                  "metallicFactor":0,"roughnessFactor":.65}})
    model.surface(revolve(profile),revolve(normals),len(model.doc["materials"])-1)


def build(name):
    model = GLB()
    model.doc.update(images=[{"bufferView":model.view(texture(name)),"mimeType":"image/png"}],
                     samplers=[{"wrapS":10497,"wrapT":33071}], textures=[{"source":0,"sampler":0}])
    model.doc["materials"].append({"pbrMetallicRoughness":{"baseColorTexture":{"index":0},
                                  "metallicFactor":0,"roughnessFactor":.85}})
    u,v = np.meshgrid(np.linspace(0,1,97),np.linspace(0,1,65))
    lon,lat = (u-.5)*2*np.pi, (.5-v)*np.pi
    sphere = np.stack((np.cos(lat)*np.sin(lon),np.sin(lat),np.cos(lat)*np.cos(lon)),axis=-1)
    axes = np.array({"Haumea":(1.32,.67,.89), "Saturn":(1,.93,1), "Jupiter":(1,.95,1),
                     "Ceres":(1,.94,1)}.get(name,(1,1,1)))
    normal = sphere/axes
    model.surface(sphere*axes,normal/np.linalg.norm(normal,axis=-1,keepdims=True),0,np.stack((u,v),axis=-1))
    if name == "Saturn":
        for inner,outer,paint,h in [(1.15,1.25,"a78369",.010),(1.25,1.38,"ceab89",.014),
                                    (1.38,1.53,"e8cba7",.019),(1.53,1.59,"d8b595",.015),
                                    (1.605,1.77,"cba787",.014)]:
            ring(model,inner,outer,paint,h)
    elif name == "Haumea":
        ring(model,1.61,1.65,"a99e94",.006)
    elif name == "Uranus":
        ring(model,1.37,1.39,"92aaa9",.005)
    model.write(OUTPUT / (name.lower()+".glb"))


if __name__ == "__main__":
    for world in WORLDS:
        build(world)
