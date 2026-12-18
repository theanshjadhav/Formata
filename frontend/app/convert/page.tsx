import { FileConverter } from "@/components/FileConverter";
import { ArrowLeftRight } from "lucide-react";

export default function ConvertPage() {
  return (
    <main className="tool-page">
      <h1>
        File <em>converter</em>
      </h1>
      <p>Convert between CSV and JSON formats.</p>
      <section className="surface">
        <h2 className="flex gap-2 items-center mb-6 font-semibold">
          <ArrowLeftRight className="text-primary" size={18} />
          Conversion settings
        </h2>
        <FileConverter />
      </section>
    </main>
  );
}
