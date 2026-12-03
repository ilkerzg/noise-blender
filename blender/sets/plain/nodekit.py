import bpy


class NK:

    def __init__(self, tree):
        self.t = tree
        self.N = tree.nodes
        self.L = tree.links
        self.geo = tree.bl_idname == "GeometryNodeTree"

    def set(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.L.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.L.new(v.outputs[0], sock)
        else:
            dv = sock.default_value
            if isinstance(v, str) or isinstance(dv, str) or not hasattr(dv, "__len__"):
                sock.default_value = v
                return
            if not isinstance(v, (list, tuple)) and not hasattr(v, "__len__"):
                v = [v] * len(dv)
            if len(v) != len(dv):
                v = list(v) + [1.0] * (len(dv) - len(v))
            sock.default_value = v

    def n(self, typ, ins=None, **props):
        nd = self.N.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            self.set(self._in(nd, k), v)
        return nd

    @staticmethod
    def _in(nd, k):
        if isinstance(k, int):
            return nd.inputs[k]
        for s in nd.inputs:
            if s.name == k and s.enabled:
                return s
        return nd.inputs[k]

    @staticmethod
    def out(nd, k=0):
        if isinstance(k, int):
            return nd.outputs[k]
        for s in nd.outputs:
            if s.name == k and s.enabled:
                return s
        return nd.outputs[k]

    def link(self, a, b):
        self.L.new(a, b)

    def m(self, op, a, b=None, c=None, clamp=False):
        nd = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(nd.inputs[i], v)
        return nd.outputs[0]

    def add(self, *xs):
        s = xs[0]
        for x in xs[1:]:
            s = self.m("ADD", s, x)
        return s

    def mul(self, *xs):
        s = xs[0]
        for x in xs[1:]:
            s = self.m("MULTIPLY", s, x)
        return s

    def vm(self, op, a, b=None, c=None, scale=None):
        nd = self.n("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(nd.inputs[i], v)
        if scale is not None:
            self.set(nd.inputs["Scale"], scale)
        return nd.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]

    def sstep(self, a, b, x):
        nd = self.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self.set(nd.inputs["Value"], x)
        self.set(nd.inputs["From Min"], a)
        self.set(nd.inputs["From Max"], b)
        self.set(nd.inputs["To Min"], 0.0)
        self.set(nd.inputs["To Max"], 1.0)
        return nd.outputs["Result"]

    def remap(self, x, a, b, c, d, clamp=True):
        nd = self.n("ShaderNodeMapRange", clamp=clamp)
        for k, v in zip(("Value", "From Min", "From Max", "To Min", "To Max"), (x, a, b, c, d)):
            self.set(nd.inputs[k], v)
        return nd.outputs["Result"]

    def mixf(self, a, b, t):
        return self.add(a, self.mul(self.m("SUBTRACT", b, a), t))

    def mixc(self, a, b, t, blend="MIX"):
        nd = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_factor=True)
        self.set(nd.inputs["Factor"], t)
        self.set(nd.inputs[6], a)
        self.set(nd.inputs[7], b)
        return nd.outputs[2]

    def sep(self, v):
        nd = self.n("ShaderNodeSeparateXYZ")
        self.set(nd.inputs[0], v)
        return nd.outputs[0], nd.outputs[1], nd.outputs[2]

    def comb(self, x, y, z):
        nd = self.n("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.set(nd.inputs[i], v)
        return nd.outputs[0]

    def attr(self, name, kind="GEOMETRY"):
        nd = self.n("ShaderNodeAttribute", attribute_type=kind, attribute_name=name)
        return nd.outputs["Fac"]

    def noise(self, vec, scale, detail=2.0, rough=.5, dims="3D", w=None, out="Fac", lac=2.0, distortion=0.0):
        nd = self.n("ShaderNodeTexNoise", noise_dimensions=dims, normalize=True)
        self.set(nd.inputs["Vector"], vec)
        self.set(nd.inputs["Scale"], scale)
        self.set(nd.inputs["Detail"], detail)
        self.set(nd.inputs["Roughness"], rough)
        self.set(nd.inputs["Lacunarity"], lac)
        self.set(nd.inputs["Distortion"], distortion)
        if w is not None:
            self.set(nd.inputs["W"], w)
        return nd.outputs[out]

    def image(self, img, vec, interp="Linear", ext="REPEAT", out="Color"):
        nd = self.n("ShaderNodeTexImage", image=img, interpolation=interp, extension=ext)
        self.set(nd.inputs["Vector"], vec)
        return nd.outputs[out]
