# Key Builders

Key builders construct the cache key for a given function call. The `DefaultKeyBuilder` uses the function and the values of the selected arguments (by default all arguments, including those collected by `*args` and `**kwargs`). The arguments must be hashable. Choose a custom builder when you need to exclude framework objects, add prefixes/versions, or convert arguments.

A key can be any hashable value (`TCacheKey`). A builder that returns `str` is fine for every storage.

The `cache` decorator accepts a key-builder factory: a callable that returns a `KeyBuilder` instance. Classes with no required constructor arguments work directly, for example `key_builder=MyKeyBuilder`.

Common parameters (DefaultKeyBuilder):
- func: the original function; used to extract signature and names.
- key_serializer: `None` (the default) keeps the argument values. With a `Serializer` type (e.g., `ReprSerializer`, `Md5Serializer`) the key is a string.
- prefix: optional string to namespace or version keys.
- delimiter: string used between argument key/value pairs of a string key.

Related pages: Concepts (key model), Examples (custom builders), and Serializers. Full reference below.

::: cachium.key_builders._abc.KeyBuilder

---

::: cachium.key_builders._default.DefaultKeyBuilder
