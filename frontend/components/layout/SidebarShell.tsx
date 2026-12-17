"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  Building2,
  ClipboardCheck,
  FileSpreadsheet,
  FileUp,
  History,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/invoices", label: "Invoices", icon: FileSpreadsheet },
  { href: "/invoices/upload", label: "Upload Invoice", icon: FileUp },
  { href: "/vendors", label: "Vendors", icon: Building2 },
  { href: "/reviews", label: "Review Queue", icon: ClipboardCheck },
  { href: "/audit-logs", label: "Audit Logs", icon: History },
];

export function SidebarShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isActive = (href: string) => {
    if (href === "/dashboard") return pathname === "/" || pathname === "/dashboard";
    if (href === "/invoices") {
      return pathname === "/invoices" || (pathname.startsWith("/invoices/") && !pathname.startsWith("/invoices/upload"));
    }
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      {/* Mobile Header */}
      <header className="sticky top-0 z-40 flex items-center justify-between bg-slate-900 px-4 py-3 text-white md:hidden">
        <Link href="/dashboard" className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-blue-400" aria-hidden="true" />
          <span className="text-sm font-bold tracking-tight">SmartDocs Invoice AI</span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label="Toggle navigation menu"
          className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <nav
          aria-label="Mobile navigation"
          className="border-b border-slate-800 bg-slate-900 px-3 py-3 text-slate-200 md:hidden"
        >
          <div className="space-y-1">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active = isActive(href);
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium ${
                    active
                      ? "bg-blue-600 text-white"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {label}
                </Link>
              );
            })}
          </div>
        </nav>
      )}

      {/* Desktop Dark Navy Sidebar */}
      <aside
        aria-label="Primary sidebar"
        className="hidden md:flex md:w-64 md:shrink-0 md:flex-col md:justify-between md:bg-slate-900 md:px-4 md:py-6 md:text-slate-100"
      >
        <div>
          <Link href="/dashboard" className="flex items-center gap-2.5 px-2 pb-6">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <span className="block text-sm font-bold tracking-tight text-white">
                SmartDocs Verify
              </span>
              <span className="block text-[11px] text-slate-400">
                Accounts Verification
              </span>
            </div>
          </Link>

          <nav aria-label="Main navigation" className="space-y-1">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active = isActive(href);
              return (
                <Link
                  key={href}
                  href={href}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    active
                      ? "bg-blue-600 text-white shadow-sm"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-800/50 p-3 text-xs text-slate-300">
          <p className="font-semibold text-white">Human-in-the-Loop</p>
          <p className="mt-1 leading-relaxed text-slate-400">
            AI never authorizes payments. Clerks must review flagged warnings and
            duplicates.
          </p>
        </div>
      </aside>

      {/* Main Light Gray Content Area */}
      <div className="flex min-w-0 flex-1 flex-col bg-slate-50">
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-8 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
