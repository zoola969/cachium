# Serializers

Serializers convert function arguments into strings for string keys. The built-in storages do not need them: by default the key holds the argument values themselves. Use a serializer for a storage that needs string keys, either in the storage (`key_serializer`, see Storages) or in `DefaultKeyBuilder(key_serializer=...)`.

Pick a serializer that is deterministic for your value types and context. ReprSerializer is a good default; Md5Serializer creates compact hashes useful for long or sensitive keys.

Two values with the same text share an entry. With StrSerializer and Md5Serializer, `1` and `"1"` are the same, because both start from `str(value)`. ReprSerializer tells them apart. An object without its own `__repr__` (or `__hash__` for StdHashSerializer) is described by its memory address, which Python reuses, so a new object can get the result of an old one.

When to use which:
- ReprSerializer: readable, good for debugging.
- StrSerializer: for values with meaningful __str__.
- StdHashSerializer: leverages Python's hash where appropriate.
- Md5Serializer: fixed-length digest for shorter keys or cross-process stability.

Related pages: Key Builders and Concepts. Full reference below.

::: cachium.serializers._abc.Serializer

---

::: cachium.serializers._repr.ReprSerializer

---

::: cachium.serializers._str.StrSerializer

---

::: cachium.serializers._std_hash.StdHashSerializer

---

::: cachium.serializers._md5.Md5Serializer
