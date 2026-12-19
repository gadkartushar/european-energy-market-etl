<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="2.0" xmlns:str="http://www.datagenic.co.uk/xslfunctions" 
	xmlns:xs="http://www.w3.org/2001/XMLSchema" exclude-result-prefixes="str">
	<!-- The tab delimited document, relative to the stylesheet location or an absolute location -->
	<xsl:param name="doc" select="'sample.txt'"/>
	<!-- The encoding for the tab delimited document -->
	<xsl:param name="enc" select="'UTF-8'"/>
	<!-- The element separator character -->
	<xsl:param name="separator" select="'&#x09;'" />
	<xsl:param name="isAlgon" select="false()" />

	<xsl:param name="useSpaceAsSeparator" select="false()"/>
	<xsl:param name="usePipeAsSeparator" select="false()"/>
	<xsl:param name="useTabAsSeparator" select="false()"/>
	<xsl:param name="ICEData" select="0"/>
	<xsl:param name="CMEData" select="'false'"/>

	<xsl:variable name="stringSeparator" select="'&quot;'" />
	
	<!-- The result XML root element name --> 
	<xsl:variable name="root" select="'file'"/>
	<!-- The result XML element name that will mark the values from a line -->
	<xsl:variable name="line" select="'line'"/>
	<!-- The result XML element name that will mark each value from the input document -->
	<xsl:variable name="entry" select="'entry'"/>

	<xsl:variable name="tokenSeparator" select="if ($useSpaceAsSeparator) then '&#x20;' else if($useTabAsSeparator) then '&#9;' else if($usePipeAsSeparator) then '&#124;' else if($separator='|') then '&#124;' else $separator"/>

	<!--
    main template
  -->
	<xsl:template name="main" match="/">
		<xsl:element name="{$root}">
			<xsl:choose>
				<xsl:when test="$isAlgon">
					<xsl:variable name="valueLine" select="unparsed-text($doc, $enc)"/>
					<xsl:variable name="formatText" select="if(contains($valueLine,'&#41;&#xD;')) then translate($valueLine,'&#41;&#xD;','&#41;~') else $valueLine"/>
					<xsl:call-template name="tLines">
						<xsl:with-param name="value" select="replace(replace(normalize-space($formatText),'~ Cycle','Cycle'),'~','&#xD;')"/>
					</xsl:call-template>
				</xsl:when>
				<xsl:otherwise>
			<xsl:call-template name="tLines">
				<xsl:with-param name="value" select="unparsed-text($doc, $enc)"/>
			</xsl:call-template>
				</xsl:otherwise>
			</xsl:choose>
		</xsl:element>
	</xsl:template>
	<!-- 
    tokenize lines 
  -->
	<xsl:template name="tLines">
		<xsl:param name="value" select="''"/>
		<xsl:analyze-string select="$value" regex="\n|\r">
			<xsl:matching-substring/>
			<xsl:non-matching-substring>
				<xsl:choose>
					<xsl:when test="$ICEData!=0">
						<xsl:variable name="formattedLine">
							<xsl:call-template name="FormattingInputLine">	
								<xsl:with-param name="line" select="."/>
							</xsl:call-template>
						</xsl:variable>			
						<xsl:if test="$formattedLine[matches(string(number(tokenize(.,$tokenSeparator)[8])),'NaN') or matches(tokenize(.,$tokenSeparator)[8],$ICEData)]">
							<xsl:variable name="tokens" select="tokenize(., $tokenSeparator)"/>
							<xsl:element name="{$line}">
								<xsl:for-each select="$tokens">
									<xsl:element name="{$entry}">
										<xsl:value-of select="translate(translate(., '^', $tokenSeparator),$stringSeparator,'')"/>
									</xsl:element>
								</xsl:for-each>
							</xsl:element>
						</xsl:if>
					</xsl:when>
					<xsl:when test="$CMEData='true' ">
						<xsl:variable name="formattedLine">
							<xsl:call-template name="FormattingInputLine">	
								<xsl:with-param name="line" select="if(matches(.,'&#34;')) then  translate(.,'&#34;','') else ."/>
							</xsl:call-template>
						</xsl:variable>
						<xsl:if test="$formattedLine[tokenize(.,$tokenSeparator)[1]='Trade Date']">
							<xsl:variable name="tokens" select="if(matches(.,'&#34;')) then tokenize(translate(.,'&#34;',''), $tokenSeparator) else tokenize(., $tokenSeparator)"/>
							<xsl:element name="{$line}">
								<xsl:for-each select="$tokens">
									<xsl:element name="{$entry}">
										<xsl:value-of select="normalize-space(translate(translate(., '^', $tokenSeparator),$stringSeparator,''))"/>
									</xsl:element>
								</xsl:for-each>
							</xsl:element>
						</xsl:if>
						<xsl:variable name="dataLine" select="if(matches(.,'&#34;')) then translate(.,'&#34;','') else ."/>
						<xsl:variable name="products" select="'TFO'"/>
						<xsl:for-each select="tokenize($products,';')">
							<xsl:variable name="prod" select="."/>
							<xsl:if test="$formattedLine[normalize-space(tokenize($dataLine,$tokenSeparator)[4])=$prod and (normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM' or normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XCBT' or normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XCME' or normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XCEC')]">
								<xsl:variable name="tokens" select="tokenize($dataLine, $tokenSeparator)"/>
								<xsl:choose>
									<xsl:when test="(($prod='NF') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XCME') or(($prod='LC')) or (($prod='LB')) or (($prod='EM') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='SE') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='EW') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='HK') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='GA') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='A8') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='UN') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='EZ') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='RU') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='KS') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='KE') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='E5') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='MBE') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='KT') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='FF') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='FP') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='E3') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='E4') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='4P') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='OB') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='CY') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='TC') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='D0') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='1W') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='1X') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='ME') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='4M') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='RY') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='NE') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])='XNYM') or (($prod='SG') and normalize-space(tokenize($dataLine,$tokenSeparator)[2])!='XCME')">
										<xsl:element name="{$line}">
											<xsl:for-each select="$tokens">
												<xsl:element name="{$entry}">
													<xsl:value-of select="normalize-space(translate(translate(., '^', $tokenSeparator),$stringSeparator,''))"/>
												</xsl:element>
											</xsl:for-each>
										</xsl:element>
									</xsl:when>								
									<xsl:when test="$prod !='NF' and $prod !='LC' and $prod !='LB' and $prod !='SE' and $prod !='EW' and $prod !='SG' and $prod !='HA' and $prod !='HK' and $prod !='GA' and $prod !='A8' and $prod !='EZ' and $prod !='UN'  and $prod !='RU' and $prod !='KS' and $prod !='KE'and $prod !='KT'and $prod !='MBE' and $prod !='E5' and $prod !='FF' and $prod !='FP' and $prod !='E3' and $prod !='E4' and $prod !='4P' and $prod != 'EM' and $prod != 'CY' and $prod != 'TC' and $prod != 'D0' and $prod != '1W' and $prod != '1X' and $prod != 'ME' and $prod != '4M' and $prod != 'OB' and $prod != 'RY'">
										<xsl:element name="{$line}">
											<xsl:for-each select="$tokens">
												<xsl:element name="{$entry}">
													<xsl:value-of select="normalize-space(translate(translate(., '^', $tokenSeparator),$stringSeparator,''))"/>
												</xsl:element>
											</xsl:for-each>
										</xsl:element>
									</xsl:when> 
									<xsl:otherwise>
										<xsl:value-of select="''"/>
									</xsl:otherwise>	
								</xsl:choose>
							</xsl:if>
						</xsl:for-each>
					</xsl:when>
					<xsl:otherwise>
						<!-- go through all lines -->
						<xsl:element name="{$line}">
							<xsl:choose>
								<!-- check if this line has stringSeparator and split line into tokens using stringSeparator -->
								<xsl:when test="contains(., $stringSeparator) and not($usePipeAsSeparator)">
									<!-- filter/replace text in this line. stringSeparators remove, every appearance of separator in text replace by ^
						for example we have line a,b,c,"e,f,g",h so in following template that will be replaced to a,b,c,e^f^g,h. Later split this formatted text 
						into tokens using separator (just ^ in token must be replaced back to separator)-->
									<xsl:variable name="formattedLine">
										<xsl:call-template name="FormattingInputLine">	
											<xsl:with-param name="line" select="."/>
										</xsl:call-template>
									</xsl:variable>
									<xsl:variable name="tokens" select="tokenize($formattedLine, $tokenSeparator)"/>
									<xsl:for-each select="$tokens">
										<xsl:element name="{$entry}">
											<xsl:value-of select="translate(., '^', $tokenSeparator)"/>
										</xsl:element>
									</xsl:for-each>
								</xsl:when>
								<xsl:when test="$usePipeAsSeparator or $tokenSeparator='|'" >
									<xsl:variable name="tokens" select="tokenize(translate(.,$tokenSeparator,';'), ';')"/>					
									<xsl:for-each select="$tokens">
										<xsl:element name="{$entry}">
											<xsl:value-of select="."/>
										</xsl:element>
									</xsl:for-each>
								</xsl:when>
								<xsl:otherwise>
									<!-- split line using separator character -->
									<xsl:variable name="tokens" select="tokenize(., $tokenSeparator)"/>
									<xsl:for-each select="$tokens">
										<xsl:element name="{$entry}">
											<xsl:value-of select="."/>
										</xsl:element>
									</xsl:for-each>
								</xsl:otherwise>
							</xsl:choose>
						</xsl:element>
					</xsl:otherwise>
				</xsl:choose>

			</xsl:non-matching-substring>
		</xsl:analyze-string>
	</xsl:template>

	<xsl:template name="FormattingInputLine">
		<xsl:param name="line"/>
		<!-- look if exist string separator in this string. Find string/text opening character -->		
		<xsl:variable name="firstPosition" select="str:index-of($line, $stringSeparator)"/>
		<xsl:choose>
			<xsl:when test="number($firstPosition) != -1">
				<!-- find string/text closing character -->
				<xsl:variable name="secondPosition" select="str:index-of($line, $stringSeparator, number($firstPosition) + 1)"/>
				<xsl:choose>
					<xsl:when test="number($secondPosition) != -1">
						<!-- cut text from the whole line -->
						<xsl:variable name="textPart" select="substring($line, number($firstPosition), number($secondPosition) - number($firstPosition) + 1)"/>
						<!-- replace string separator by '' and separator substitute by '^'-->
						<xsl:variable name="formattedTextPart" select="translate(translate($textPart, $tokenSeparator, '^'), $stringSeparator, '')"/>
						<!-- take this text part from the line and substitute with formatted text -->
						<xsl:variable name="replacedTextPart" select="concat(substring-before($line, $stringSeparator), $formattedTextPart, substring($line, number($secondPosition) + 1))"/>
						<!--call again this template, and check if we still find text portion in the line-->
						<xsl:call-template name="FormattingInputLine">
							<xsl:with-param name="line" select="$replacedTextPart"/>
						</xsl:call-template>
					</xsl:when>
					<xsl:otherwise>
						<!-- if line has just one stringSeparator, then we just remove that string separator -->
						<xsl:sequence select="translate($line, $stringSeparator, '')"/>
					</xsl:otherwise>
				</xsl:choose>
			</xsl:when>
			<xsl:otherwise>
				<xsl:sequence select="$line"/>
			</xsl:otherwise>
		</xsl:choose>
	</xsl:template>

	<!-- find index of specific character in the string -->
	<xsl:function name="str:index-of" as="xs:double">
		<xsl:param name="text" as="xs:string?"/>
		<xsl:param name="pattern" as="xs:string?"/>
		<xsl:sequence select="if (contains($text, $pattern)) then string-length(substring-before($text, $pattern)) + 1 else -1"/>
	</xsl:function>

	<!-- find index of specific character in the string, starting from specific position -->
	<xsl:function name="str:index-of" as="xs:double">
		<xsl:param name="text" as="xs:string?"/>
		<xsl:param name="pattern" as="xs:string?"/>
		<xsl:param name="collation" as="xs:double"/>
		<xsl:variable name="tempString" select="substring($text, $collation)"/>
		<xsl:sequence select="if (contains($tempString, $pattern)) then (string-length(substring-before($tempString, $pattern)) + $collation) else -1"/>
	</xsl:function>



</xsl:stylesheet>

<!-- Stylus Studio meta-information - (c) 2004-2008. Progress Software Corporation. All rights reserved.

<metaInformation>
	<scenarios>
		<scenario default="yes" name="Scenario1" userelativepaths="yes" externalpreview="no" url="carboncer_090204.xls" htmlbaseurl="" outputurl="" processortype="saxon8" useresolver="yes" profilemode="0" profiledepth="" profilelength="" urlprofilexml=""
		          commandline="" additionalpath="" additionalclasspath="" postprocessortype="none" postprocesscommandline="" postprocessadditionalpath="" postprocessgeneratedext="" validateoutput="no" validator="internal" customvalidator="">
			<advancedProp name="sInitialMode" value=""/>
			<advancedProp name="bSchemaAware" value="true"/>
			<advancedProp name="bXsltOneIsOkay" value="true"/>
			<advancedProp name="bXml11" value="false"/>
			<advancedProp name="iValidation" value="0"/>
			<advancedProp name="bExtensions" value="true"/>
			<advancedProp name="iWhitespace" value="0"/>
			<advancedProp name="sInitialTemplate" value=""/>
			<advancedProp name="bTinyTree" value="true"/>
			<advancedProp name="bUseDTD" value="false"/>
			<advancedProp name="bWarnings" value="true"/>
			<advancedProp name="iErrorHandling" value="fatal"/>
		</scenario>
	</scenarios>
	<MapperMetaTag>
		<MapperInfo srcSchemaPathIsRelative="yes" srcSchemaInterpretAsXML="no" destSchemaPath="" destSchemaRoot="" destSchemaPathIsRelative="yes" destSchemaInterpretAsXML="no"/>
		<MapperBlockPosition></MapperBlockPosition>
		<TemplateContext></TemplateContext>
		<MapperFilter side="source"></MapperFilter>
	</MapperMetaTag>
</metaInformation>
-->