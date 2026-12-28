# Blood compiler notes

Two problems we hit in the compiler. Both were run again with Blood 0.0.25 on macOS 26.5.2 (arm64) on 2026-12-28, with
the results below. Neither produced a wrong program: the compiler refused a correct one.

## The length of a view in a struct parameter

`src/main.blood`:

```blood
namespace bug

struct Zip { data: view [u8] }

fn size(zip: Zip) -> u64 { zip.data.len() }

pub fn main() needs { std.sys.Stdio } {
    let data: Vec<u8> = [1, 2]
    let zip = Zip { data: data.view_of() }
    std.sys.Stdio.eprintln("${size(zip)}")
}
```

`package.blood`:

```blood
Package {
    name: "bug"
    version: "0.1.0"
    src: "src"
    entry: "bug.main"
    toolchain: "0.0.25"
}
```

- **Command:** `blood check --all-errors` or `blood run`
- **What happens:** the program is refused while it is lowered, with an internal rule number instead of a reason:

  ```text
  [lower] unsupported construct: invalid_bir (rule 33) (bug:bug.size) at src/main.blood:5:28 (expr 0)
  ```

- **What should happen:** it prints `2`, as it does for a field of type `view str`, or for `zip.data[0]`, which compile.
- **Workaround:** `zip.data[..].len()`. A `for` loop over `zip.data` works too. `let d = zip.data` and then `d.len()` is
  refused in the same way.

## A cached value next to a mutable argument

This one needs the types of this project. We could not make it show in a program of its own. A cache that holds an
`Option<Layout>` in a loop is refused at the call to `read_item`, although that returns a number.

Put this into `src/pptx/cache.blood` of this repository:

```blood
namespace docling.pptx

priv fn read_item(item: Layout, mut zip: docling.zip.Zip) -> u32 fails { docling.Error } {
    if zip.count() == 0 { fail .Malformed { what: "empty" } }
    item.styles
}

pub fn use_cache(mut zip: docling.zip.Zip, n: u32) -> u32 fails { docling.Error } {
    let cache: Option<Layout> = .None
    let result: u32 = 0
    for i in 0..n {
        if i % 2 == 0 {
            let loaded = read_layout(mut zip, "x")?
            cache = .Some(loaded)
        }
        if cache is .Some(item) { result += read_item(item, mut zip)? }
    }
    result
}
```

- **Command:** `blood check --all-errors`
- **What happens:**

  ```text
  [lower] unsupported ownership: BIR ownership rule BorrowedReturn: function returns a borrowed register as owned
  (docling:docling.pptx.use_cache) at src/pptx/cache.blood:16:45 (expr 33)
  ```

- **What should happen:** it compiles. `item.styles` is a `u32`, so nothing borrowed leaves the function. Without the
  `mut zip` argument the same code compiles.
- **Workaround:** the converter keeps the layout in a vector of one element, clears it when another layout is needed, and
  passes the layout by index.
