# Repository and build choices

Start at the unit that ships. Trace its entry point through its manifest,
tests, CI and release target. Check contributor instructions, sibling modules,
lockfiles, tool wrappers and the nearest working example. Preserve established
conventions. A feature request alone gives no reason to reorganize a project.

| Situation | Where the change belongs |
|---|---|
| Single application or library | Keep a single build root. Group code around behavior and ownership. Put tests where the native runner discovers them. |
| Monorepo | Use the existing workspace and its dependency graph. Each deployable owns its runtime settings and packaging. Root commands select the changed units and affected consumers. |
| Separate repositories | Respect independent builds, versions and release permissions. Check consumers against a published contract. Sequence compatible changes across repositories and report any unverified consumer. |

When starting fresh, choose the simplest language-native or framework-supported
toolchain that covers dependency resolution, test discovery and the required
artifact. Check the installed tools and current ecosystem guidance before
settling the choice. For example, look first at a Cargo package for Rust or
a Go module for Go. For an existing JVM service, keep its working build wrapper.
Use the ecosystem's reproducibility mechanism for the project type.

Keep app wiring, configuration and effects at the entry boundary. Keep tests
close to the behavior, using either colocated files or a separate suite as the
ecosystem expects. Share a package when several consumers need the same
contract. Introduce a workspace coordinator or container only for a concrete
dependency, packaging or isolation need. Resolve changes to ownership,
deployment boundaries or tool migrations with the user before committing to them.
