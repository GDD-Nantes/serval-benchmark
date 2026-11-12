package se.liu.ida.hefquin.federation.access.impl.reqproc;

import java.net.http.HttpClient;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;

import org.apache.jena.query.Query;
import org.apache.jena.query.QueryExecution;
import org.apache.jena.query.QuerySolution;
import org.apache.jena.query.ResultSet;
import org.apache.jena.rdfconnection.RDFConnection;
import org.apache.jena.rdfconnection.RDFConnectionRemote;
import org.apache.jena.sparql.core.Var;
import org.apache.jena.sparql.engine.binding.Binding;
import org.apache.jena.sparql.engine.binding.BindingBuilder;
import se.liu.ida.hefquin.base.data.impl.SolutionMappingImpl;
import org.apache.jena.sparql.exec.http.QueryExecutionHTTPBuilder;

import se.liu.ida.hefquin.base.data.SolutionMapping;
import se.liu.ida.hefquin.base.data.utils.SolutionMappingUtils;
import se.liu.ida.hefquin.base.net.http.HttpClientProvider;
import se.liu.ida.hefquin.base.utils.BuildInfo;
import se.liu.ida.hefquin.federation.access.FederationAccessException;
import se.liu.ida.hefquin.federation.access.SPARQLRequest;
import se.liu.ida.hefquin.federation.access.SolMapsResponse;
import se.liu.ida.hefquin.federation.access.impl.response.SolMapsResponseImpl;
import se.liu.ida.hefquin.federation.members.SPARQLEndpoint;

public class SPARQLRequestProcessorImpl implements SPARQLRequestProcessor
{
	protected final HttpClient httpClient;
	protected final long overallTimeout;

	public SPARQLRequestProcessorImpl() {
		this(-1L, -1L);
	}

	/**
	 * The given timeouts are specified in milliseconds. Any value {@literal <=} 0 means no timeout.
	 */
	public SPARQLRequestProcessorImpl( final long connectionTimeout, final long overallTimeout ) {
		httpClient = HttpClientProvider.client(connectionTimeout);
		this.overallTimeout = overallTimeout;
	}

	@Override
	public SolMapsResponse performRequest( final SPARQLRequest req,
	                                       final SPARQLEndpoint fm ) {
		return performRequestWithQueryExecutionHTTP(req, fm);
		//return performRequestWithRDFConnection(req, fm);
	}

	protected SolMapsResponse performRequestWithQueryExecutionHTTP( final SPARQLRequest req,
	                                                                final SPARQLEndpoint fm ) {
		// see https://jena.apache.org/documentation/sparql-apis/#query-execution

		final Date requestStartTime = new Date();

		// SERVAL patch (2026-11-09): Jena's algebra renames the variables of sub-queries (?/x), which HeFQUIN
		// keeps in its plans but which is not valid SPARQL; they are given valid names in the request
		// (?__hefquinScope1_x) and their original names back in the solutions.
		final EncodedQuery encoded = encode( req.getQuery().asJenaQuery().toString() );

		final QueryExecution qe;
		try {
			final QueryExecutionHTTPBuilder builder = QueryExecutionHTTPBuilder.create()
					.endpoint(   fm.getURL() )
					.httpClient( httpClient )
					.query(      encoded.query )
					.timeout(    overallTimeout, TimeUnit.MILLISECONDS )
					.httpHeader( "User-Agent", BuildInfo.getUserAgent() );

					if ( fm.getAuthenticationInformation() != null )
						fm.getAuthenticationInformation().applyTo( builder );

					qe = builder.build();
		}
		catch ( final Exception e ) {
			final String msg = "Initiating the remote execution of a query at " +
					"the SPARQL endpoint with service URI " + fm.getServiceURI() +
					" caused an exception (type: " + e.getClass().getName() +
					") with the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		final ResultSet result;
		try {
			result = qe.execSelect();
		}
		catch ( final Exception e ) {
			final String msg = "Performing the remote execution of a query at " +
					"the SPARQL endpoint with service URI " + fm.getServiceURI() +
					" caused an exception (type: " + e.getClass().getName() +
					") with the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		// consume the query result
		final List<SolutionMapping> solMaps = new ArrayList<>();
		try {
			while ( result.hasNext() ) {
				final QuerySolution s = result.next();
				solMaps.add( encoded.renamed.isEmpty() ? SolutionMappingUtils.createSolutionMapping(s) : decode(s, encoded.renamed) );
			}
		}
		catch ( final Exception e ) {
			try { result.close(); } catch ( final Exception ex ) { ex.printStackTrace(); }

			final String msg = "Consuming the result of a query executed at " +
					"the SPARQL endpoint with service URI " + fm.getServiceURI() +
					" caused an exception (type: " + e.getClass().getName() +
					") with the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		result.close();

		return new SolMapsResponseImpl(solMaps, requestStartTime);
	}

	/** SERVAL patch: a query string with valid variable names, and the map from new names to the original ones. */
	protected static class EncodedQuery {
		final String query;
		final Map<String,String> renamed;
		EncodedQuery( final String query, final Map<String,String> renamed ) { this.query = query; this.renamed = renamed; }
	}

	// a variable renamed by Jena's algebra: ? or $, one or more slashes, a name; not inside an IRI
	protected static final Pattern RENAMED_VAR = Pattern.compile("(?<![\\w<\"'/#=&])([?$])(/+)([A-Za-z_][A-Za-z0-9_]*)");

	protected static EncodedQuery encode( final String query ) {
		final Map<String,String> renamed = new HashMap<>();
		final Matcher m = RENAMED_VAR.matcher(query);
		final StringBuilder sb = new StringBuilder();
		while ( m.find() ) {
			final String original = m.group(2) + m.group(3);
			final String fresh = "__hefquinScope" + m.group(2).length() + "_" + m.group(3);
			renamed.put(fresh, original);
			m.appendReplacement( sb, Matcher.quoteReplacement(m.group(1) + fresh) );
		}
		m.appendTail(sb);
		return new EncodedQuery( sb.toString(), renamed );
	}

	protected static SolutionMapping decode( final QuerySolution s, final Map<String,String> renamed ) {
		final BindingBuilder b = Binding.builder();
		s.varNames().forEachRemaining( name -> {
			final String original = renamed.getOrDefault(name, name);
			b.add( Var.alloc(original), s.get(name).asNode() );
		});
		return new SolutionMappingImpl( b.build() );
	}

	protected SolMapsResponse performRequestWithRDFConnection( final SPARQLRequest req,
	                                                           final SPARQLEndpoint fm ) {
		// see https://jena.apache.org/documentation/sparql-apis/#ttrdfconnectiontt

		final Query query = req.getQuery().asJenaQuery();
		final MySolutionConsumer sink = new MySolutionConsumer();

		final Date requestStartTime = new Date();

		final RDFConnection conn;
		try {
			conn = RDFConnectionRemote.service( fm.getURL() )
					.httpClient(httpClient)
					.build();
		}
		catch ( final Exception e ) {
			final String msg = "Creating the connection to the SPARQL endpoint " +
					"with service URI " + fm.getServiceURI() + " caused an " +
					"exception (type: " + e.getClass().getName() + ") with " +
					"the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		try {
			conn.querySelect(query, sink);
		}
		catch ( final Exception e ) {
			try { conn.close(); } catch ( final Exception ex ) { ex.printStackTrace(); }

			final String msg = "Running the remote execution of a query at " +
					"the SPARQL endpoint with service URI " + fm.getServiceURI() +
					" caused an exception (type: " + e.getClass().getName() +
					") with the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		try {
			conn.close();
		}
		catch ( final Exception e ) {
			final String msg = "Creating the connection to the SPARQL endpoint " +
					"with service URI " + fm.getServiceURI() + " caused an " +
					"exception (type: " + e.getClass().getName() + ") with " +
					"the following message: " + e.getMessage();
			return new SolMapsResponseImpl(
					new FederationAccessException(msg,e,req,fm),
					requestStartTime );
		}

		return new SolMapsResponseImpl(sink.solMaps, requestStartTime);
	}


	protected static class MySolutionConsumer implements Consumer<QuerySolution>
	{
		public final List<SolutionMapping> solMaps = new ArrayList<>();

		@Override
		public void accept( final QuerySolution s ) {
			solMaps.add( SolutionMappingUtils.createSolutionMapping(s) );
		}

	} // end of MySolutionConsumer

}
