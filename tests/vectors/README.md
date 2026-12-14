# Hash vectors

Inputs for the canonical body and `approved_hash` rules in
`docs/reference.md`, with the expected SHA-256 values in `vectors.json`.
The expected values were computed independently of the package. Any
implementation of the rules must produce the same values.

| Key in `vectors.json` | Operation | Expectation |
| --- | --- | --- |
| `approved` | Hash of an approved text | The given hash |
| `documents` | Hash of a document's body | The given hash |
| `rejected` | The operation named by the key | An error |

The files are stored byte for byte (`.gitattributes`). Do not reformat them.
