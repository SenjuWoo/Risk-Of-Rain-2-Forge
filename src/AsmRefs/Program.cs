// Reads the referenced assemblies out of a compiled mod without loading or executing it.
// System.Reflection.Metadata parses the PE file as data, so an untrusted DLL is never resolved or run.
// Output is one JSON object on stdout: { assembly, version, references: [{ name, version }] }

using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;

if (args.Length != 1 || !File.Exists(args[0]))
{
    Console.Error.WriteLine("usage: asmrefs <assembly.dll>");
    return 2;
}

// Exit codes are the contract with the forge: 2 no such file, 3 the file is not a readable managed assembly.
// Any other nonzero exit means the host could not run this program at all, which says nothing about the file.
using var stream = File.OpenRead(args[0]);
using var pe = new PEReader(stream);
string name, version;
var references = new List<object>();
try
{
    if (!pe.HasMetadata)
    {
        Console.Error.WriteLine("not a managed assembly");
        return 3;
    }
    // Metadata is read lazily: a damaged heap or table only fails when the string or row is fetched, so the
    // whole read sits inside the catch, not just the header.
    MetadataReader reader = pe.GetMetadataReader();
    name = reader.IsAssembly ? reader.GetString(reader.GetAssemblyDefinition().Name) : "";
    version = reader.IsAssembly ? reader.GetAssemblyDefinition().Version.ToString() : "";
    foreach (AssemblyReferenceHandle handle in reader.AssemblyReferences)
    {
        AssemblyReference reference = reader.GetAssemblyReference(handle);
        references.Add(new { name = reader.GetString(reference.Name), version = reference.Version.ToString() });
    }
}
catch (Exception error) when (error is BadImageFormatException or InvalidOperationException
                              or ArgumentException or IOException)
{
    // A truncated or corrupt image is a refusal of the file, not a crash of the reader.
    Console.Error.WriteLine($"not a managed assembly: {error.Message}");
    return 3;
}

Console.WriteLine(JsonSerializer.Serialize(new { assembly = name, version, references }));
return 0;
