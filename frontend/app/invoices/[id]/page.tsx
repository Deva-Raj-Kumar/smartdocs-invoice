import { InvoiceWorkspace } from "@/components/invoices/InvoiceWorkspace";

interface InvoiceDetailPageProps {
  params: Promise<{ id: string }>;
}

export default async function InvoiceDetailPage({ params }: InvoiceDetailPageProps) {
  const { id } = await params;
  const numericId = Number(id);

  if (!Number.isInteger(numericId) || numericId <= 0) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm font-medium text-red-800">
        Invalid invoice identifier.
      </div>
    );
  }

  return <InvoiceWorkspace invoiceId={numericId} />;
}
