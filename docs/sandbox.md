# Docker-free worker

The execution backend uses an unprivileged Linux account on a disposable x86-64 KVM worker. The Windows controller can classify, render reports and analyze a campaign independently. The current backend runs locally on the Linux worker. It does not implement a remote transport.

Use a reviewed Linux kernel and a reviewed, credential-free base initramfs. The kernel needs KVM-compatible x86 boot support, serial console, initramfs, procfs, sysfs, devtmpfs, tmpfs and the QEMU firmware configuration sysfs driver built in (`CONFIG_FW_CFG_SYSFS=y`). If a stock distro kernel builds that driver as a module (`CONFIG_FW_CFG_SYSFS=m`), place the matching distro-signed uncompressed `qemu_fw_cfg.ko` at `/lib/modules/qemu_fw_cfg.ko` inside the base archive; `worker/init` loads it before any untrusted file is extracted or executed when `/sys/firmware/qemu_fw_cfg` is absent. The base archive must contain /bin/busybox, /usr/bin/python3, pytest, coverage.py, the target's reviewed offline runtime dependencies and a usable /dev/console. These artifacts are operator inputs. Do not package a developer home directory into the guest.

From the trusted checkout, assemble a new bundle directory:

```sh
python worker/build_bundle.py --kernel /trusted/bzImage --base-initramfs /trusted/base.cpio.gz --out /trusted/proofgate-worker
proofgate doctor
proofgate verify --repo /trusted/clones/OWNER/REPO --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input" --worker /trusted/proofgate-worker --output result.json
```

The builder appends the guest supervisor and adapter and records hashes for both boot artifacts. Each run copies and verifies those artifacts in a private temporary directory. Fixed arguments select KVM, disable default devices and networking, and supply a read-only request through fw_cfg. No project files are mounted from the host. Guest RAM, virtual CPU count, workspace, process count, wall time and aggregate output are bounded. The supervisor drops privileges before starting pytest. The emulator must support QEMU seccomp and exit-with-parent. Use separate host-level quotas and a dedicated worker account. [QEMU invocation reference](https://www.qemu.org/docs/master/system/invocation.html)

A clean VM exit must include a structured serial result. An unavailable emulator, boot failure, malformed response, timeout or output limit produces incomplete evidence. Doctor checks local prerequisites without booting the VM. The December 2026 proof of concept exercised synthetic Python changes on Linux/KVM. Rebuild the bundle after changing guest code. Independent isolation review and live validation of the updated worker remain open.

On an approved worker, the opt-in acceptance fixture can be selected with `PROOFGATE_TEST_VM_BUNDLE=/trusted/proofgate-worker uv run --locked pytest -q tests/test_live_replay.py`. It creates disposable Git objects and expects the original suite to pass and the candidate assertion to distinguish base from head across twelve VM runs.

## JavaScript worker profile

For CommonJS tests, include reviewed installations of /usr/bin/node and /opt/proofgate/node_modules/jest/bin/jest.js in the base archive, together with the project's offline dependencies. Rebuild the bundle with the supplied builder so that it contains the guest Jest driver and candidate-coverage reporter. The controller selects the adapter from the trusted target configuration. The driver uses Jest's in-band JSON output and run-by-path selection. A suite load error or inconsistent counts produces incomplete evidence. The opt-in transition fixture reads PROOFGATE_TEST_JEST_VM_BUNDLE. Live JavaScript replay has not been exercised here. [Jest CLI reference](https://jestjs.io/docs/cli)

## TypeScript worker setup (experimental Jest extension)

Use a rebuilt guest with the `jest-ts` profile. Under `/opt/proofgate/node_modules`, provision reviewed compatible versions of Jest, Babel Jest (`babel-jest`), `@babel/core`, `@babel/preset-typescript`, `@babel/preset-react` and `@babel/plugin-transform-modules-commonjs`. Include reviewed runtime dependencies, including React's JSX runtime for JSX tests. The fixed Babel configuration disables repository Babel configuration. Suites run in Jest's Node environment. Coverage for transformed TypeScript is unknown until source-line mapping has been validated. Run the opt-in transition fixture on an approved Linux/KVM worker with `PROOFGATE_TEST_TYPESCRIPT_VM_BUNDLE` pointing to the reviewed bundle.

## Go worker profile

For a single-module Go repository, set `adapter: go` in the trusted configuration. Include the reviewed toolchain at /usr/local/go and any offline module dependencies at /opt/proofgate/go-mod. The guest disables module downloads, automatic toolchain updates and cgo. It allocates half of the configured workspace budget to an executable tmpfs for generated test binaries and compiler caches. Build size and cold compilation time must fit that profile.

The guest indexes declarations with the Go standard library parser, selects candidate functions by owning test file, and records package-qualified file paths and subtest names from the JSON event stream. A generic Go test failure supplies weak behavioral evidence. Feature coverage is currently unavailable for Go. Nested modules, ambiguous declarations and custom TestMain functions require review. The opt-in fixture uses PROOFGATE_TEST_GO_VM_BUNDLE. [Go test event reference](https://pkg.go.dev/cmd/test2json)
