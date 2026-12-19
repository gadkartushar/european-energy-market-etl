<?xml version="1.0" encoding="utf-8"?>
<xsl:stylesheet version="2.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform" xmlns:xs="http://www.w3.org/2001/XMLSchema" 
	xmlns:date="http://exslt.org/dates-and-times" xmlns:str="http://www.datagenic.co.uk/xslfunctions" exclude-result-prefixes="str date xs">

	<xsl:param name="useProperties" select="'true'"/>

	<xsl:template match="/">
		<gdmx:GdmxGD34 xmlns:gdmx="http://www.datagenicgroup.com/GDMX">
			<xsl:variable name="root" select="BidAskCurves/*[self::MarketArea or self::Market]/DeliveryDay"/>
			<xsl:variable name="periodInFile" select="$root/Day/text()"/>

			<xsl:variable name="periodCode" select="concat(substring($periodInFile,7,4),substring($periodInFile,4,2),substring($periodInFile,1,2))"/>
			<model>
				<xsl:attribute name="template" select="'template://HUPX_AGG_CURVE'"/>
				<xsl:attribute name="uri" select="concat('model://HUPX_AGG_CURVE/EU.EL.HU.HUPX.DA.CURVE.',$periodCode)"/>
				<xsl:attribute name="create">true</xsl:attribute>
				<xsl:attribute name="name" select="concat('EU.EL.HU.HUPX.DA.CURVE.',$periodCode)"/>
				<xsl:attribute name="description" select="concat('HUPX Hungary Electricity Aggregated Curve Day Ahead Hourly ',$periodCode)"/>
				<xsl:attribute name="defaultProfile" select="'AGG_CURVE'"/>
				<xsl:if test="$useProperties='true'">
					<properties>
						<property name="SUPPLIERCD" value="{'HUPX'}"/>
						<property name="SUPPLIERDESC" value="{'HUPX'}"/>
						<property name="REGIONCD" value="{'EU'}"/>
						<property name="REGIONDESC" value="{'Europe'}"/>
						<property name="PRODUCTCD" value="{'EL'}"/>
						<property name="PRODUCTDESC" value="{'Electricity'}"/>
						<property name="MODELCD" value="{concat('EU.EL.HU.HUPX.DA.CURVE.',$periodCode)}"/>
						<property name="MODELDESC" value="{concat('HUPX Hungary Electricity Aggregated Curve Day Ahead Hourly ',$periodCode)}"/>
						<property name="HUBCD" value="{'HU'}"/>
						<property name="HUBDESC" value="{'Hungary'}"/>
						<property name="UNITSCD" value="{'MWH'}"/>
						<property name="UNITSDESC" value="{'Megawatt Hour'}"/>
						<property name="SECTYPECD" value="{'DA'}"/>
						<property name="SECTYPEDESC" value="{'Day Ahead'}"/>
						<property name="BASECURRCD" value="{'EUR'}"/>
						<property name="BASECURRDESC" value="{'Euro'}"/>
						<property name="PERIODCD" value="{$periodCode}"/>
						<property name="PERIODDESC" value="{concat('Day ',$periodCode)}"/>				
						<property name="TIMEZONE" value="{'CET'}"/>
						<property name="RELATIVE" value="{'FALSE'}"/>
						<property name="FREQUENCY" value="{'HOURLY'}"/>
						<property name="AGG_CURVE" value="{'Aggregated Curve'}"/>
						<property name="COMMODITY" value="{'EUROPEAN POWER'}"/>
						<property name="PRODUCT" value="{'AGGREGATED CURVE'}"/>
						<property name="MARKETBASIS" value="{'HUNGARY'}"/>
						<property name="SESSDESC" value="{'HOURLY'}"/>
						<property name="DELIVERYCD" value="{'DA'}"/>
						<property name="MV_SEC_TYPE" value="SP"/>
					</properties>
					<profiles>
						<profile name="AGG_CURVE" dataType="AGG_CURVE" currency="EUR" unit="MWH" currencyProvider="" timeZone="CET">         
							<aggregatedCurves>
								<xsl:for-each select="$root/TimeStep">
									<xsl:variable name="dataLines" select="current()"/>
									<xsl:variable name="hour" select="TimeStepID/text()"/>
									<xsl:if test="$hour!='3B' and string(number($hour))!='NaN'">
										<aggregatedCurve date="{concat(substring($periodInFile,7,4),'-',substring($periodInFile,4,2),'-',substring($periodInFile,1,2),'T',format-number(number($hour)-1,'00'),':00:00.000')}" hour="{number($hour)-1}" processLog="{''}">
											<xsl:for-each select="$dataLines/Purchase">								
												<agg volume="{Volume/text()}" price="{Price/text()}"  side="1" /> 
											</xsl:for-each>
											<xsl:for-each select="$dataLines/Sell">								
												<agg volume="{Volume/text()}" price="{Price/text()}"  side="0" /> 
											</xsl:for-each>
										</aggregatedCurve>
									</xsl:if>
									<xsl:if test="string(number($hour))='NaN'">
										<xsl:message select="concat('Invalid Hour ',$hour)"/>
									</xsl:if>									
								</xsl:for-each>						
							</aggregatedCurves>
						</profile>
					</profiles>
				</xsl:if>
			</model>
		</gdmx:GdmxGD34>
	</xsl:template>
</xsl:stylesheet>
