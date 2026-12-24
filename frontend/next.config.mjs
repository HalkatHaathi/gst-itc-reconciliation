// Bills are photographed on phones: the default 1 MB limit on an upload refuses most of them. The backend refuses anything over 8 MB.
export default { experimental: { serverActions: { bodySizeLimit: "12mb" } } };
