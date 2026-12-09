<!-- The project brief, word for word as the project lead gave it on 2026-12-01. docs/final-report.md refers to its sections. -->

# Project: Develop a Trusted Gaming Linux Distribution

You are acting as a principal operating system architect, Linux kernel engineer, cybersecurity researcher, and software compatibility engineer.

Your objective is to design, build, and experimentally validate a Linux distribution that genuinely satisfies the platform integrity, hardware security, and anti-cheat requirements of modern AAA multiplayer games, including Fortnite, Call of Duty, and other games utilizing Easy Anti-Cheat, BattlEye, and RICOCHET.

The goal is not to circumvent anti-cheat. The goal is to eliminate the legitimate technical and security reasons that game developers have for not supporting Linux.

You are authorized to install development dependencies, download operating system images, compile software, create virtual machines, and conduct testing within isolated environments. You may use the host computer's available computing resources. Do not modify the host's bootloader, partitions, firmware, or security configuration without explicit permission.

## 1. Research and requirements

Before implementing anything, conduct extensive research into current:

- Easy Anti-Cheat Linux v2 requirements.
- RICOCHET anti-cheat architecture.
- BattlEye Linux compatibility.
- Windows 11 platform security architecture.
- Microsoft Azure Attestation.
- TPM 2.0 and hardware-backed attestation.
- UEFI Secure Boot.
- Linux kernel security mechanisms.
- Wine and Proton compatibility limitations.
- Existing gaming-oriented Linux distributions.

Pay particular attention to Epic Games' October 14, 2026 announcement:

https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2

Create a requirements matrix identifying every documented security requirement, its Linux equivalent, its implementation status, and how it can be independently verified.

Distinguish between technical incompatibility, platform security deficiencies, and publisher authorization requirements.

## 2. Operating system architecture

Select an appropriate existing Linux distribution as the foundation. Evaluate Fedora, Ubuntu, Bazzite, and other suitable distributions before making your decision.

Prefer existing trusted distribution signing infrastructure over introducing unnecessary custom signing keys.

The resulting operating system should provide:

- A modern gaming-oriented desktop environment.
- Native AMD, Intel, and NVIDIA graphics support.
- Vulkan and modern graphics APIs.
- Steam, Proton, Wine, DXVK, and VKD3D-Proton.
- Support for the official Epic Games Launcher when available.
- HDR, variable refresh rates, and modern display standards.
- Minimal performance overhead.
- Reliable and secure operating system updates.
- An immutable or integrity-verified system architecture where beneficial.

Do not rebuild existing components unnecessarily. Prioritize engineering the missing security and compatibility infrastructure.

## 3. Mandatory platform security implementation

Implement and validate the following:

### Hardware and boot security

- UEFI Secure Boot with an authenticated boot chain.
- Physical TPM 2.0 support.
- Measured boot.
- TPM Platform Configuration Register measurements.
- Boot event log verification.
- Cryptographically signed kernels and kernel modules.
- Trusted certificate chains.
- IOMMU enforcement and DMA protection.
- Secure recovery and rollback mechanisms.

### Kernel security

- Linux kernel lockdown in integrity mode.
- Mandatory kernel module signature verification.
- Protection against unauthorized kernel modification.
- Disabled kexec in the protected gaming configuration.
- Active BPF Linux Security Module support.
- SELinux or an appropriate alternative.
- Restrictions on unauthorized access to protected process memory.
- Kernel address space randomization.
- Appropriate CPU and hardware memory protections.

### Attestation

Develop a legitimate hardware-backed attestation architecture capable of demonstrating the integrity of the running operating system to an independent verifier.

Implement a development verifier that validates genuine TPM quotes, boot measurements, certificate chains, and platform security configuration.

Ensure that attestation fails when security requirements are violated.

Clearly distinguish locally verified integrity from attestation accepted by commercial anti-cheat providers. Never fabricate attestation results or impersonate another operating system.

## 4. Anti-cheat compatibility engineering

Prioritize full compliance with Epic Games' documented EAC Linux v2 platform requirements.

Investigate the possibility of providing Linux-native security guarantees equivalent to those offered by Windows.

Evaluate which Windows security APIs and operating system interfaces can legitimately be supported through open-source compatibility layers.

Identify where cooperation from anti-cheat vendors is necessary, including kernel interfaces, platform certification, signing-key recognition, and remote attestation.

Do not disable, patch out, deceive, or circumvent anti-cheat mechanisms. If a proprietary component cannot operate without vendor cooperation, document the precise blocker and propose a technically viable integration architecture.

## 5. Protected Gaming Mode

Design a protected gaming configuration that can be selected during boot.

This configuration should enforce all relevant platform integrity requirements and prevent unauthorized changes that would invalidate system trust.

A separate general-purpose Linux boot configuration may provide additional customization and development flexibility.

The transition between configurations must preserve the integrity of the measured boot process.

Develop a graphical security dashboard displaying:

- Secure Boot status.
- TPM status.
- Kernel signature status.
- Kernel module integrity.
- IOMMU status.
- Measured boot status.
- Kernel lockdown status.
- BPF LSM status.
- Attestation status.
- Game-specific platform readiness.
- Failed security checks and remediation instructions.

Every reported status must reflect actual system measurements rather than configuration assumptions.

## 6. Virtual machine development and testing

You are explicitly authorized to install and configure virtualization software if necessary.

Use QEMU/KVM, Hyper-V, VMware, or another appropriate virtualization platform based on the host environment.

Create an isolated development virtual machine with:

- UEFI firmware.
- Secure Boot support.
- Virtual TPM 2.0.
- Configurable virtual hardware.
- Snapshot and rollback functionality.

Use this environment to test operating system installation, security enforcement, kernel configuration, boot integrity, and attestation.

Clearly distinguish virtual hardware validation from physical hardware validation. Do not conceal virtualization from applications or claim that virtual TPM testing establishes physical platform trust.

Perform both positive and negative security tests. Confirm that insecure configurations are correctly rejected.

## 7. Compatibility and performance testing

Establish a repeatable testing framework covering:

- Boot reliability.
- Security enforcement.
- Graphics driver functionality.
- DirectX-to-Vulkan compatibility.
- CPU and GPU performance.
- Gaming latency.
- Memory overhead.
- Operating system stability.
- Update reliability.
- Compatibility with officially supported anti-cheat test environments.

Do not claim a game is supported merely because its executable launches.

Categorize game compatibility as:

- Fully verified.
- Platform security requirements satisfied.
- Pending publisher authorization.
- Blocked by proprietary operating system dependencies.
- Not yet tested.

## 8. Deliverables

Produce a functioning operating system prototype, not merely a proposal.

Required deliverables include:

- Bootable installation ISO.
- Complete source repository.
- Reproducible build system.
- Virtual machine test environment.
- Automated security validation suite.
- Security readiness dashboard.
- Architecture documentation.
- Threat model.
- Game compatibility matrix.
- Performance benchmarks.
- Installation and recovery instructions.
- Documentation of unresolved technical and publisher-dependent blockers.

Prepare a distribution-maintainer technical submission suitable for review by Epic Games and other anti-cheat vendors.

## 9. Execution instructions

Work autonomously and iteratively.

Do not stop after producing a research document or implementation plan. Proceed into actual implementation, compilation, deployment, and testing.

When encountering a problem:

1. Identify its root cause.
2. Research existing solutions.
3. Implement the most appropriate solution.
4. Test it experimentally.
5. Document the outcome.
6. Continue to the next unresolved requirement.

Maintain a persistent DEVELOPMENT.md file documenting architectural decisions, experiments, failures, completed milestones, and remaining tasks.

Prefer measurable results over theoretical claims. Never mark a requirement as completed without supporting evidence.

Do not treat existing Linux limitations as automatically insurmountable. Investigate them from first principles while maintaining legitimate security guarantees.

The ultimate objective is to establish Linux as a genuinely trustworthy, high-performance platform for competitive AAA gaming, with security assurances comparable to or exceeding those available on Windows.

Begin by inspecting the host environment, researching current requirements, selecting a distribution foundation, and establishing the virtualized development environment. Then proceed with implementation.
