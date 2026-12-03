

class Tree:
    def __init__(self, nt):
        self.nt = nt
        self.x = 0

    def n(self, typ, *, name=None, loc=None, **props):
        node = self.nt.nodes.new(typ)
        if name:
            node.name = node.label = name
        node.location = loc or (self.x, 0)
        self.x += 40
        for k, v in props.items():
            setattr(node, k, v)
        return node

    @staticmethod
    def sock(sockets, key):
        if hasattr(key, "is_output"):
            return key
        if isinstance(key, int):
            return sockets[key]
        for s in sockets:
            if s.enabled and (s.identifier == key or s.name == key):
                return s
        for s in sockets:
            if s.identifier == key or s.name == key:
                return s
        raise KeyError(f"no socket {key!r} in {[ (s.name, s.identifier) for s in sockets]}")

    def link(self, a, b):
        if isinstance(a, tuple):
            a = self.sock(a[0].outputs, a[1])
        if isinstance(b, tuple):
            b = self.sock(b[0].inputs, b[1])
        return self.nt.links.new(a, b)

    def set(self, node, key, value):
        self.sock(node.inputs, key).default_value = value

    def wire(self, node, **inputs):
        for k, v in inputs.items():
            k = k.replace("__", " ")
            if isinstance(v, tuple) and len(v) == 2 and hasattr(v[0], "outputs"):
                self.link(v, (node, k))
            elif hasattr(v, "is_output"):
                self.link(v, (node, k))
            else:
                self.set(node, k, v)
        return node

    def math(self, op, a=None, b=None, c=None, clamp=False):
        m = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        return (m, 0)

    def vmath(self, op, a=None, b=None, scale=None):
        m = self.n("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)) and len(v) == 3 and isinstance(v[0], (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                self.sock(m.inputs, "Scale").default_value = scale
            else:
                self.link(scale, self.sock(m.inputs, "Scale"))
        out = "Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"
        return (m, out)

    def mix(self, a, b, fac, dtype="RGBA", blend="MIX", clamp=False):
        m = self.n("ShaderNodeMix", data_type=dtype, blend_type=blend, clamp_result=clamp)
        A = [s for s in m.inputs if s.name == "A" and s.enabled][0]
        Bs = [s for s in m.inputs if s.name == "B" and s.enabled][0]
        for sock, v in ((A, a), (Bs, b)):
            if isinstance(v, (tuple, list)) and not hasattr(v[0], "outputs"):
                sock.default_value = tuple(v) + ((1.0,) if dtype == "RGBA" and len(v) == 3 else ())
            elif isinstance(v, (int, float)):
                sock.default_value = v
            else:
                self.link(v, sock)
        f = self.sock(m.inputs, "Factor")
        if isinstance(fac, (int, float)):
            f.default_value = fac
        else:
            self.link(fac, f)
        return (m, [s for s in m.outputs if s.enabled][0])

    def value(self, v, name=None):
        node = self.n("ShaderNodeValue", name=name)
        node.outputs[0].default_value = v
        return (node, 0)

    def rgb(self, c, name=None):
        node = self.n("ShaderNodeRGB", name=name)
        node.outputs[0].default_value = tuple(c) + (1.0,)
        return (node, 0)

    def srange(self, v, a, b, c=0.0, d=1.0, clamp=True, interp="LINEAR"):
        m = self.n("ShaderNodeMapRange", interpolation_type=interp, clamp=clamp)
        self.link(v, (m, "Value"))
        for key, x in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)):
            if isinstance(x, (int, float)):
                self.set(m, key, x)
            else:
                self.link(x, (m, key))
        return (m, "Result")
